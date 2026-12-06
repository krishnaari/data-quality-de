"""Root-cause drill-down for a failed table partition, plus a recommended corrective action.

Aggregates say *that* a load is wrong. To say *why*, the agent goes to row level, but only inside
the failed partition:

  missing or extra rows   key-level diff, then profiles the missing rows against the loaded ones
                          (an extract cutoff shows up as "every missing row was created after the
                          latest loaded row")
  duplicated rows         duplicate keys and the load batches that wrote them
  wrong values            key-level comparison of one column on matched keys, then
                          - for metrics: which slice the bad rows share, and whether the target value
                            equals a different source column (a mapping swap)
                          - for attributes: which source value turned into which target value
                            (a lookup that returns NULL for a code)
"""
from __future__ import annotations

from collections import Counter

from .config import KEY_SAMPLE_LIMIT, LOW_CARDINALITY
from .model import mapping_from_db


def _where(t: dict, alias: str, p: str) -> tuple[str, tuple]:
    conds, params = [], ()
    if alias == "s" and t["source_filter"]:
        conds.append(f"({t['source_filter']})")
    part = t["source_partition"] if alias == "s" else t["target_partition"]
    if part and p != "ALL":
        conds.append(f"{alias}.{part} = ?")
        params = (p,)
    return " AND ".join(conds) or "1 = 1", params


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.005
    return str(a) == str(b)


def _fmt(v) -> str:
    return "NULL" if v is None else f"{v:,.2f}" if isinstance(v, float) else str(v)


# ---------------- row level helpers ----------------

def key_diff(t: dict, p: str, src, tgt) -> dict:
    ws, ps = _where(t, "s", p)
    wt, pt = _where(t, "t", p)
    skeys = {str(r[0]) for r in src.execute(f"SELECT s.{t['source_key']} FROM {t['source_table']} s WHERE {ws}", ps)}
    tcount = Counter(str(r[0]) for r in tgt.execute(f"SELECT t.{t['target_key']} FROM {t['target_table']} t WHERE {wt}", pt))
    return {"missing": sorted(skeys - set(tcount)), "extra": sorted(set(tcount) - skeys),
            "duplicates": sorted(k for k, n in tcount.items() if n > 1), "source_keys": len(skeys)}


def _source_rows(t: dict, p: str, src, extra_cols: dict[str, str] | None = None) -> dict[str, dict]:
    ws, ps = _where(t, "s", p)
    sel = ", ".join(["s.*"] + [f"{e} AS \"__{n}\"" for n, e in (extra_cols or {}).items()])
    return {str(r[t["source_key"]]): dict(r) for r in src.execute(f"SELECT {sel} FROM {t['source_table']} s WHERE {ws}", ps)}


def _profile(bad: list[dict], good: list[dict], skip: set[str]) -> list[str]:
    """Traits shared by the bad rows and rare among the good rows."""
    findings = []
    if not bad:
        return findings
    for col in bad[0]:
        if col in skip or col.startswith("__"):
            continue
        bvals = [r[col] for r in bad]
        gvals = [r[col] for r in good]
        if all(isinstance(v, str) and len(v) >= 16 and v[10] == " " for v in bvals if v) and gvals:
            gmax = max((v for v in gvals if v), default=None)
            bmin = min((v for v in bvals if v), default=None)
            if gmax and bmin and bmin > gmax:
                findings.append(f"every one of them has {col} after {gmax[11:16]}, later than any loaded row "
                                f"(missing rows from {bmin[11:16]} to {max(v for v in bvals if v)[11:16]})")
            continue
        if len(set(gvals) | set(bvals)) > LOW_CARDINALITY:
            continue
        top, n = Counter(bvals).most_common(1)[0]
        base = sum(v == top for v in gvals) / max(len(gvals), 1)
        if n / len(bad) >= 0.9 and base <= 0.5:
            findings.append(f"{n} of {len(bad)} have {col} = {top!r} (vs {base:.0%} of correct rows)")
    return findings


def _row_compare(t: dict, col: dict, p: str, src, tgt, metrics: dict[str, str]) -> dict:
    """Compare one mapped column on matched keys. Returns mismatched rows with source context."""
    srows = _source_rows(t, p, src, {"value": col["source_expression"], **{f"m_{k}": e for k, e in metrics.items()}})
    wt, pt = _where(t, "t", p)
    trows = {}
    for r in tgt.execute(f"SELECT t.{t['target_key']}, t.{col['target_column']} FROM {t['target_table']} t WHERE {wt}", pt):
        trows.setdefault(str(r[0]), r[1])
    matched = [k for k in srows if k in trows]
    bad = [k for k in matched if not _same(srows[k]["__value"], trows[k])]
    return {"matched": len(matched), "bad": bad, "srows": srows, "trows": trows}


# ---------------- findings ----------------

def _missing(run_id, t, c, kd, src, tgt) -> dict | None:
    if not kd["missing"]:
        return None
    rows = _source_rows(t, c["partition_value"], src)
    bad = [rows[k] for k in kd["missing"]]
    good = [r for k, r in rows.items() if k not in set(kd["missing"])]
    traits = _profile(bad, good, {t["source_key"]})
    n = len(kd["missing"])
    cutoff = next((x for x in traits if " after " in x), None)
    finding = f"{n} of {kd['source_keys']} source rows are missing from {t['target_table']}"
    finding += (" for " + c["partition_value"] if c["partition_value"] != "ALL" else "") + ". "
    finding += ("The missing rows share: " + "; ".join(traits) + "." if traits else "No common trait among the missing rows.")
    if cutoff:
        cause = "Late-arriving rows: the extract ran before the source finished writing the business date, so rows created after the cutoff were never loaded."
        action = (f"Reload {t['target_table']} for {c['partition_value']}. Change the extract to wait for the source's end-of-day marker, "
                  "or use a created_at watermark with an overlap window, and keep this reconciliation as a gate before publishing.")
    else:
        cause = "Rows were dropped between extract and load (filter, failed insert or rejected records)."
        action = f"Compare the load's reject log with the {n} keys in dq_key_exception, fix the cause and reload {c['partition_value']}."
    return {"check_id": f"{t['target_table']}.KEY_DISTINCT.{t['target_key']}", "finding": finding, "root_cause": cause,
            "recommended_action": action, "owner": "Data engineering"}


def _duplicates(run_id, t, c, kd, tgt) -> dict | None:
    if not kd["duplicates"]:
        return None
    wt, pt = _where(t, "t", c["partition_value"])
    batches = [dict(r) for r in tgt.execute(f"SELECT t.batch_id, COUNT(*) AS n FROM {t['target_table']} t WHERE {wt} "
                                            "GROUP BY 1 ORDER BY 1", pt)]
    n = len(kd["duplicates"])
    finding = f"{n} business keys appear more than once in {t['target_table']} for {c['partition_value']}."
    if len(batches) > 1:
        finding += " The partition was written by " + ", ".join(f"{b['batch_id']} ({b['n']} rows)" for b in batches) + "."
        cause = "The batch was loaded twice: a retry appended rows instead of replacing the partition, so the load is not idempotent."
        action = (f"Delete batch {batches[-1]['batch_id']}. Make the load idempotent: MERGE on {t['target_key']}, or delete and "
                  f"re-insert the {t['target_partition']} partition in one transaction.")
    else:
        cause = "The source extract or a join in the pipeline produced repeated keys."
        action = f"Deduplicate on {t['target_key']} (keep the latest record) and check the pipeline joins for fan-out."
    return {"check_id": f"{t['target_table']}.DUPLICATE_KEYS.{t['target_key']}", "finding": finding, "root_cause": cause,
            "recommended_action": action, "owner": "Data engineering"}


def _value_mismatch(run_id, t, c, column: str, src, tgt) -> dict | None:
    col = t["columns"][column]
    metrics = {k: v["source_expression"] for k, v in t["columns"].items() if v["role"] == "metric" and k != column}
    rc = _row_compare(t, col, c["partition_value"], src, tgt, metrics)
    if not rc["bad"]:
        return None                                   # aggregates differ only because of missing or duplicate rows
    bad = [rc["srows"][k] for k in rc["bad"]]
    good = [r for k, r in rc["srows"].items() if k in rc["trows"] and k not in set(rc["bad"])]
    n, part = len(bad), c["partition_value"]
    where = f" for {part}" if part != "ALL" else ""
    if col["role"] == "metric":
        traits = _profile(bad, good, {t["source_key"]})
        swaps = [k for k in metrics if sum(_same(rc["srows"][key][f"__m_{k}"], rc["trows"][key]) for key in rc["bad"]) >= 0.9 * n]
        finding = (f"{column} differs on {n} of {rc['matched']} matched rows{where}. "
                   + ("Those rows share: " + "; ".join(traits) + ". " if traits else "")
                   + (f"On those rows the target value equals the source mapping for {swaps[0]} "
                      f"({t['columns'][swaps[0]]['transformation']}), not '{col['transformation']}'." if swaps else ""))
        if swaps:
            cause = f"Mapping error in the pipeline: {column} is populated from {t['columns'][swaps[0]]['source_columns']} " \
                    f"(the source of {swaps[0]}) instead of {col['source_columns']}" + \
                    (f" when {traits[0].split(' have ')[1].split(' (')[0]}" if traits else "") + "."
            action = (f"Fix the pipeline to load {column} as '{col['transformation']}' as the mapping document specifies, "
                      f"then reprocess every affected business date and re-run this validation.")
        else:
            cause = f"The pipeline's calculation of {column} does not match the documented rule '{col['transformation']}'."
            action = f"Review the {column} transformation in the pipeline against the mapping document and reprocess the partition."
        return {"check_id": f"{t['target_table']}.SUM.{column}", "finding": finding, "root_cause": cause,
                "recommended_action": action, "owner": "Data engineering"}
    pairs = Counter((rc["srows"][k]["__value"], rc["trows"][k]) for k in rc["bad"])
    (sv, tv), cnt = pairs.most_common(1)[0]
    raw = [x.strip() for x in (col["source_columns"] or "").split(",") if x.strip()]
    codes = sorted({str(rc["srows"][k][raw[0]]) for k in rc["bad"] if rc["srows"][k]["__value"] == sv}) if raw else []
    finding = (f"{column} differs on {n} of {rc['matched']} matched rows{where}. Most common: source value {_fmt(sv)!s}"
               + (f" (code {', '.join(codes)})" if codes and str(sv) not in codes else "") + f" became {_fmt(tv)} in the target on {cnt} rows.")
    if tv is None and "LOOKUP" in (col["transformation"] or "").upper():
        cause = f"The pipeline's lookup for {column} has no entry for {', '.join(codes) or _fmt(sv)}, so those rows load as NULL."
        action = ("Refresh the pipeline's lookup from the reference table, map unmatched codes to an 'Unknown' member instead of NULL, "
                  "and alert on unmatched codes. Then reload the table.")
        owner = "Data engineering, with the reference data steward"
    elif tv is None:
        cause = f"The transformation for {column} returns NULL for some source values."
        action = f"Handle every source value in the {column} rule (add a default) and reload."
        owner = "Data engineering"
    else:
        cause = f"The pipeline transforms {column} differently from the documented rule '{col['transformation'] or 'direct'}'."
        action = f"Align the pipeline with the mapping document for {column} and reload."
        owner = "Data engineering"
    return {"check_id": f"{t['target_table']}.COUNT_DISTINCT.{column}", "finding": finding, "root_cause": cause,
            "recommended_action": action, "owner": owner}


def diagnose_partition(run_id: str, c: dict, failed: list[dict], src, tgt) -> list[dict]:
    t = mapping_from_db(tgt)[c["target_table"]]
    kd = key_diff(t, c["partition_value"], src, tgt)
    out = []
    for f in (_missing(run_id, t, c, kd, src, tgt), _duplicates(run_id, t, c, kd, tgt)):
        if f:
            out.append(f)
    if kd["extra"]:
        out.append({"check_id": f"{t['target_table']}.KEY_DISTINCT.{t['target_key']}",
                    "finding": f"{len(kd['extra'])} keys in the target do not exist in the filtered source for {c['partition_value']}.",
                    "root_cause": "Rows were loaded that the documented source filter excludes, or were deleted in the source after loading.",
                    "recommended_action": "Check the pipeline filter against the mapping document, and handle source deletes (soft-delete flag or CDC).",
                    "owner": "Data engineering"})
    cols = []
    for r in failed:
        if r["check_type"] in ("SUM", "COUNT_DISTINCT", "NULL_COUNT") and r["column_name"] not in cols:
            cols.append(r["column_name"])
    for col in cols:
        f = _value_mismatch(run_id, t, c, col, src, tgt)
        if f and not any(o["check_id"].split(".")[-1] == col for o in out):
            out.append(f)
    for kind, keys in (("missing_in_target", kd["missing"]), ("extra_in_target", kd["extra"]),
                       ("duplicate_in_target", kd["duplicates"])):
        tgt.executemany("INSERT INTO dq_key_exception VALUES (?,?,?,?,?)",
                        [(run_id, c["target_table"], c["partition_value"], k, kind) for k in keys[:KEY_SAMPLE_LIMIT]])
    for o in out:
        o.update({"run_id": run_id, "target_table": c["target_table"], "partition_value": c["partition_value"]})
        tgt.execute("INSERT INTO dq_diagnosis VALUES (:run_id, :target_table, :partition_value, :check_id, :finding, "
                    ":root_cause, :recommended_action, :owner)", o)
    tgt.commit()
    return out
