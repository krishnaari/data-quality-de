"""Build the validation model: turn the mapping into reconciliation checks stored in the cloud database.

Every check is a pair of aggregate queries, one per side, grouped by the load partition
(business date) so a failure points at the batch that caused it:

  ROW_COUNT       COUNT(*)                       source (after the documented filter) vs target
  KEY_DISTINCT    COUNT(DISTINCT business key)   every source record arrived
  DUPLICATE_KEYS  rows - distinct keys           target only, must be 0
  SUM             SUM(transformed metric)        e.g. SUM(gross_amount_cents / 100.0) vs SUM(gross_amount)
  COUNT_DISTINCT  COUNT(DISTINCT transformed attribute)   lookups and code mappings kept every value
  NULL_COUNT      rows where the value is NULL   a transformation did not lose values
"""
from __future__ import annotations

import json
from datetime import datetime

from . import db
from .config import REPORTS_DIR
from .mapping import ColumnMap, Mapping, TableMap

SUM_TOLERANCE = 0.01


def _sides(t: TableMap) -> tuple[str, str, str, str]:
    ps = f"s.{t.source_partition}" if t.source_partition else "'ALL'"
    pt = f"t.{t.target_partition}" if t.target_partition else "'ALL'"
    ws = f"({t.source_filter})" if t.source_filter else "1 = 1"
    wt = "1 = 1"
    if t.source_partition:
        ws += f" AND s.{t.source_partition} BETWEEN :start_date AND :end_date"
        wt += f" AND t.{t.target_partition} BETWEEN :start_date AND :end_date"
    return ps, pt, ws, wt


def _q(table: str, alias: str, part: str, agg: str, where: str) -> str:
    return f"SELECT {part} AS partition_value, {agg} AS value\nFROM {table} {alias}\nWHERE {where}\nGROUP BY 1"


def checks_for(t: TableMap, cols: list[ColumnMap], document_id: str) -> list[dict]:
    ps, pt, ws, wt = _sides(t)
    out = []

    def add(kind, column, s_agg, t_agg, severity, desc, tol=0.0):
        out.append({"check_id": f"{t.target_table}.{kind}" + (f".{column}" if column else ""), "document_id": document_id,
                    "pipeline": t.pipeline, "target_table": t.target_table, "check_type": kind, "column_name": column,
                    "source_sql": _q(t.source_table, "s", ps, s_agg, ws) if s_agg else None,
                    "target_sql": _q(t.target_table, "t", pt, t_agg, wt), "tolerance_abs": tol,
                    "severity": severity, "description": desc})

    add("ROW_COUNT", None, "COUNT(*)", "COUNT(*)", "error", "Row count matches the filtered source")
    add("KEY_DISTINCT", t.target_key, f"COUNT(DISTINCT s.{t.source_key})", f"COUNT(DISTINCT t.{t.target_key})", "error",
        "Every source business key is present in the target")
    add("DUPLICATE_KEYS", t.target_key, None, f"COUNT(*) - COUNT(DISTINCT t.{t.target_key})", "error",
        "No business key appears more than once in the target")
    for c in cols:
        e = c.source_expression
        if c.role == "metric":
            add("SUM", c.target_column, f"ROUND(SUM({e}), 2)", f"ROUND(SUM(t.{c.target_column}), 2)", "error",
                f"Total of {c.target_column} matches the source after '{c.transformation}'", SUM_TOLERANCE)
        if c.role in ("attribute", "date"):
            add("COUNT_DISTINCT", c.target_column, f"COUNT(DISTINCT {e})", f"COUNT(DISTINCT t.{c.target_column})", "error",
                f"Distinct values of {c.target_column} match the source after '{c.transformation or 'direct'}'")
        if c.role in ("attribute", "metric", "date"):
            add("NULL_COUNT", c.target_column, f"SUM(CASE WHEN {e} IS NULL THEN 1 ELSE 0 END)",
                f"SUM(CASE WHEN t.{c.target_column} IS NULL THEN 1 ELSE 0 END)", "error" if not c.nullable else "warn",
                f"{c.target_column} has the same number of NULLs as the transformed source")
    return out


def build(m: Mapping, con=None) -> dict:
    """Persist the mapping and its checks in the validation model tables. Re-running with a new document
    version updates checks in place and deactivates checks the document no longer implies."""
    errors = [i for i in m.issues if i["severity"] == "error"]
    if errors:
        return {"built": False, "reason": "the mapping document has errors; fix them first", "issues": errors}
    con = con or db.target()
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    con.execute("INSERT OR REPLACE INTO dq_mapping_document VALUES (?,?,?,?,?,?,?)",
                (m.document_id, ", ".join(m.documents), ",".join(sorted({d.rsplit('.', 1)[-1] for d in m.documents})),
                 len(m.tables), len(m.columns), json.dumps(m.issues), now))
    con.execute("DELETE FROM dq_mapping_table WHERE document_id = ?", (m.document_id,))
    con.execute("DELETE FROM dq_mapping_column WHERE document_id = ?", (m.document_id,))
    checks = []
    for t in m.tables:
        con.execute("INSERT INTO dq_mapping_table VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (m.document_id, t.pipeline, t.target_table, t.source_table, t.source_filter or None,
                     t.source_partition or None, t.target_partition or None, t.source_key, t.target_key, t.load_type))
        cols = m.columns_for(t.target_table)
        for c in cols:
            con.execute("INSERT INTO dq_mapping_column VALUES (?,?,?,?,?,?,?,?)",
                        (m.document_id, c.target_table, c.target_column, c.source_columns, c.transformation,
                         c.source_expression or "-", c.role, int(c.nullable)))
        checks += checks_for(t, cols, m.document_id)
    for k in checks:
        con.execute("""INSERT INTO dq_validation_check (check_id, document_id, pipeline, target_table, check_type, column_name,
                       source_sql, target_sql, tolerance_abs, severity, description, is_active)
                       VALUES (:check_id, :document_id, :pipeline, :target_table, :check_type, :column_name, :source_sql,
                               :target_sql, :tolerance_abs, :severity, :description, 1)
                       ON CONFLICT (check_id) DO UPDATE SET document_id = excluded.document_id, source_sql = excluded.source_sql,
                         target_sql = excluded.target_sql, tolerance_abs = excluded.tolerance_abs, severity = excluded.severity,
                         description = excluded.description, is_active = 1""", k)
    ids = [k["check_id"] for k in checks]
    tables = sorted({t.target_table for t in m.tables})
    con.execute(f"UPDATE dq_validation_check SET is_active = 0 WHERE target_table IN ({','.join('?' * len(tables))}) "
                f"AND check_id NOT IN ({','.join('?' * len(ids))})", tables + ids)
    con.commit()
    sql_file = export_sql(checks)
    by_type: dict[str, int] = {}
    for k in checks:
        by_type[k["check_type"]] = by_type.get(k["check_type"], 0) + 1
    return {"built": True, "document_id": m.document_id, "checks": len(checks), "by_type": by_type,
            "by_table": {t: sum(1 for k in checks if k["target_table"] == t) for t in tables}, "sql_file": str(sql_file)}


def export_sql(checks: list[dict]):
    """Write the generated checks as a readable SQL file, so reviewers can see exactly what is compared."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / "validation_checks.sql"
    parts = ["-- Reconciliation checks generated from the source-to-target mapping document.",
             "-- :start_date and :end_date bound the business dates being validated.\n"]
    for k in checks:
        parts.append(f"-- {k['check_id']}  [{k['severity']}]  {k['description']}")
        if k["source_sql"]:
            parts.append(f"-- source\n{k['source_sql']};")
        parts.append(f"-- target\n{k['target_sql']};\n")
    path.write_text("\n".join(parts))
    return path


def active_checks(con=None, pipelines: list[str] | None = None) -> list[dict]:
    con = con or db.target()
    rows = db.rows(con, "SELECT * FROM dq_validation_check WHERE is_active = 1 ORDER BY target_table, check_id")
    return [r for r in rows if not pipelines or r["pipeline"] in pipelines]


def mapping_from_db(con=None) -> dict:
    """The latest mapping stored in the validation model, keyed by target table."""
    con = con or db.target()
    doc = con.execute("SELECT document_id FROM dq_mapping_document ORDER BY parsed_at DESC LIMIT 1").fetchone()
    if not doc:
        return {}
    out = {}
    for t in db.rows(con, "SELECT * FROM dq_mapping_table WHERE document_id = ?", (doc[0],)):
        t["columns"] = {c["target_column"]: c for c in db.rows(
            con, "SELECT * FROM dq_mapping_column WHERE document_id = ? AND target_table = ?", (doc[0], t["target_table"]))}
        out[t["target_table"]] = t
    return out
