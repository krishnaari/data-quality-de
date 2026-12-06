"""Run the validation model: execute each check on both sides, compare, and decide completeness.

Source and target are separate systems, so the engine never joins across them. Each side computes
its own aggregates where the data lives, grouped by business date, and only the small result sets
are compared. Row-level work happens only in diagnose.py, and only for partitions that failed.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from . import db, diagnose
from .config import BUSINESS_DATES
from .model import active_checks

COMPLETENESS_ORDER = ["INCOMPLETE", "DUPLICATED", "EXTRA_ROWS", "INACCURATE", "COMPLETE_WITH_WARNINGS", "COMPLETE"]


def _values(con, sql: str, start: str, end: str) -> dict[str, float]:
    params = {"start_date": start, "end_date": end} if ":start_date" in sql else {}
    return {str(r[0]): (r[1] if r[1] is not None else 0) for r in con.execute(sql, params)}


def _status(check: dict, s, t) -> tuple[str, float | None, float | None]:
    if check["source_sql"] is None:                    # target-only invariant: must be zero
        diff = t or 0
    else:
        diff = round((t or 0) - (s or 0), 4)
    pct = round(100.0 * diff / s, 4) if s else None
    ok = abs(diff) <= float(check["tolerance_abs"] or 0)
    return ("pass" if ok else "fail" if check["severity"] == "error" else "warn"), diff, pct


def classify(results: list[dict]) -> str:
    """Completeness status of one table and partition, from its check results."""
    by = {r["check_type"]: r for r in results if r["column_name"] is None or r["check_type"] in ("KEY_DISTINCT", "DUPLICATE_KEYS")}
    if all(r["status"] == "pass" for r in results):
        return "COMPLETE"
    if all(r["status"] in ("pass", "warn") for r in results):
        return "COMPLETE_WITH_WARNINGS"
    rc, kd, dup = by.get("ROW_COUNT"), by.get("KEY_DISTINCT"), by.get("DUPLICATE_KEYS")
    if (rc and rc["target_value"] < rc["source_value"]) or (kd and kd["target_value"] < kd["source_value"]):
        return "INCOMPLETE"
    if dup and dup["status"] == "fail":
        return "DUPLICATED"
    if (rc and rc["target_value"] > rc["source_value"]) or (kd and kd["target_value"] > kd["source_value"]):
        return "EXTRA_ROWS"
    return "INACCURATE"


def run(start_date: str | None = None, end_date: str | None = None, pipelines: list[str] | None = None,
        diagnose_failures: bool = True) -> dict:
    start_date, end_date = start_date or BUSINESS_DATES[0], end_date or BUSINESS_DATES[-1]
    src, tgt = db.source(), db.target()
    checks = active_checks(tgt, pipelines)
    if not checks:
        return {"error": "no validation model; build it from the mapping document first"}
    run_id, started = str(uuid.uuid4()), datetime.now().isoformat(sep=" ", timespec="seconds")
    results = []
    for c in checks:
        s_vals = _values(src, c["source_sql"], start_date, end_date) if c["source_sql"] else {}
        t_vals = _values(tgt, c["target_sql"], start_date, end_date)
        for p in sorted(set(s_vals) | set(t_vals)):
            s = s_vals.get(p, 0) if c["source_sql"] else None
            t = t_vals.get(p, 0)
            status, diff, pct = _status(c, s, t)
            results.append({"run_id": run_id, "check_id": c["check_id"], "pipeline": c["pipeline"],
                            "target_table": c["target_table"], "check_type": c["check_type"], "column_name": c["column_name"],
                            "partition_value": p, "source_value": s, "target_value": t, "difference": diff,
                            "difference_pct": pct, "status": status})
    tables = {}
    for r in results:
        tables.setdefault((r["pipeline"], r["target_table"], r["partition_value"]), []).append(r)
    completeness = []
    for (pl, tbl, p), rs in sorted(tables.items()):
        rc = next((r for r in rs if r["check_type"] == "ROW_COUNT"), None)
        completeness.append({"run_id": run_id, "pipeline": pl, "target_table": tbl, "partition_value": p,
                             "completeness_status": classify(rs),
                             "source_rows": int(rc["source_value"]) if rc else None,
                             "target_rows": int(rc["target_value"]) if rc else None,
                             "failed_checks": [r["check_id"] for r in rs if r["status"] != "pass"]})
    failed = sum(r["status"] == "fail" for r in results)
    warned = sum(r["status"] == "warn" for r in results)
    tgt.execute("INSERT INTO dq_validation_run VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, checks[0]["document_id"], start_date, end_date, ",".join(sorted({c["pipeline"] for c in checks})),
                 len(results), failed, warned, "FAILED" if failed else "WARN" if warned else "PASSED", started,
                 datetime.now().isoformat(sep=" ", timespec="seconds")))
    tgt.executemany("INSERT INTO dq_validation_result VALUES (:run_id, :check_id, :partition_value, :source_value, "
                    ":target_value, :difference, :difference_pct, :status)", results)
    tgt.executemany("INSERT INTO dq_pipeline_completeness VALUES (?,?,?,?,?,?,?,?)",
                    [(c["run_id"], c["pipeline"], c["target_table"], c["partition_value"], c["completeness_status"],
                      c["source_rows"], c["target_rows"], ",".join(c["failed_checks"]) or None) for c in completeness])
    tgt.commit()
    diagnoses = []
    if diagnose_failures:
        for c in completeness:
            if c["completeness_status"] not in ("COMPLETE", "COMPLETE_WITH_WARNINGS"):
                failed_rs = [r for r in tables[(c["pipeline"], c["target_table"], c["partition_value"])] if r["status"] != "pass"]
                diagnoses += diagnose.diagnose_partition(run_id, c, failed_rs, src, tgt)
    return {"run_id": run_id, "start_date": start_date, "end_date": end_date, "checks_run": len(results),
            "failed": failed, "warned": warned, "status": "FAILED" if failed else "WARN" if warned else "PASSED",
            "completeness": completeness, "results": results, "diagnoses": diagnoses}


def pipeline_status(run: dict) -> list[dict]:
    """One line per pipeline: worst completeness status across its partitions."""
    out = {}
    for c in run["completeness"]:
        k = (c["pipeline"], c["target_table"])
        cur = out.setdefault(k, {"pipeline": c["pipeline"], "target_table": c["target_table"], "status": "COMPLETE",
                                 "partitions": 0, "failed_partitions": []})
        cur["partitions"] += 1
        if COMPLETENESS_ORDER.index(c["completeness_status"]) < COMPLETENESS_ORDER.index(cur["status"]):
            cur["status"] = c["completeness_status"]
        if c["completeness_status"] not in ("COMPLETE", "COMPLETE_WITH_WARNINGS"):
            label = "full table" if c["partition_value"] == "ALL" else c["partition_value"]
            cur["failed_partitions"].append(f"{label} ({c['completeness_status']})")
    return list(out.values())


def latest_run(con=None) -> dict | None:
    con = con or db.target()
    r = con.execute("SELECT * FROM dq_validation_run ORDER BY finished_at DESC, rowid DESC LIMIT 1").fetchone()
    if not r:
        return None
    run = dict(r)
    run["completeness"] = db.rows(con, "SELECT * FROM dq_pipeline_completeness WHERE run_id = ?", (run["run_id"],))
    for c in run["completeness"]:
        c["failed_checks"] = (c["failed_checks"] or "").split(",") if c["failed_checks"] else []
    run["results"] = db.rows(con, """SELECT r.*, c.pipeline, c.target_table, c.check_type, c.column_name
                                     FROM dq_validation_result r JOIN dq_validation_check c USING (check_id)
                                     WHERE run_id = ?""", (run["run_id"],))
    run["diagnoses"] = db.rows(con, "SELECT * FROM dq_diagnosis WHERE run_id = ?", (run["run_id"],))
    return run
