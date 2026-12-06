"""Read source-to-target (STT) mapping documents and compile them into a mapping model.

Supported documents
  .xlsx  the usual STT workbook: a "Table Mapping" sheet and a "Column Mapping" sheet
  .csv   a pair of files: <name>_tables.csv and <name>_columns.csv
  .md    a written mapping spec with a table-mapping table and a column-mapping table
  a folder of any of the above (merged)

Transformation rules are written the way analysts write them in STT documents and compiled to SQL
for the source side:
  direct / blank                        -> the source column
  any SQL expression                    -> used as is            e.g.  gross_amount_cents / 100.0
  CONCAT(a, b, ...)                     -> a || b || ...
  LOOKUP(ref_table, code_col -> value_col)  -> correlated lookup on the reference table
  MAP(col: A=Alpha, B=Beta)             -> CASE col WHEN 'A' THEN 'Alpha' ... END
  system generated                      -> not compared (surrogate keys, audit columns)
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

TABLE_HEADERS = {
    "pipeline": "pipeline", "target table": "target_table", "source table": "source_table",
    "source filter": "source_filter", "load type": "load_type",
    "business key (source)": "source_key", "business key (target)": "target_key",
    "partition column (source)": "source_partition", "partition column (target)": "target_partition",
}
COLUMN_HEADERS = {
    "target table": "target_table", "target column": "target_column", "target data type": "target_type",
    "nullable": "nullable", "source table": "source_table", "source column(s)": "source_columns",
    "source column": "source_columns", "transformation rule": "transformation", "transformation": "transformation",
    "check role": "role", "notes": "notes",
}
ROLES = {"key", "metric", "attribute", "date", "partition", "audit"}


@dataclass
class TableMap:
    pipeline: str
    target_table: str
    source_table: str
    source_filter: str = ""
    load_type: str = "incremental"
    source_key: str = ""
    target_key: str = ""
    source_partition: str = ""
    target_partition: str = ""


@dataclass
class ColumnMap:
    target_table: str
    target_column: str
    source_columns: str = ""
    transformation: str = ""
    target_type: str = ""
    nullable: bool = True
    role: str = ""
    notes: str = ""
    source_expression: str = ""


@dataclass
class Mapping:
    documents: list[str] = field(default_factory=list)
    tables: list[TableMap] = field(default_factory=list)
    columns: list[ColumnMap] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    document_id: str = ""

    def table(self, name: str) -> TableMap:
        return next(t for t in self.tables if t.target_table == name)

    def columns_for(self, name: str) -> list[ColumnMap]:
        return [c for c in self.columns if c.target_table == name]

    def to_dict(self) -> dict:
        return {"document_id": self.document_id, "documents": self.documents,
                "tables": [asdict(t) for t in self.tables], "columns": [asdict(c) for c in self.columns],
                "issues": self.issues}


# ---------------- readers ----------------

def _norm(rows: list[dict], headers: dict) -> list[dict]:
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            key = headers.get(str(k or "").strip().lower())
            if key:
                d[key] = "" if v is None else str(v).strip()
        if any(d.values()):
            out.append(d)
    return out


def _kind(header: list[str]) -> str | None:
    h = {str(x or "").strip().lower() for x in header}
    if {"target column", "transformation rule"} <= h or {"target column", "transformation"} <= h:
        return "columns"
    if {"pipeline", "target table", "source table"} <= h:
        return "tables"
    return None


def _read_xlsx(path: Path) -> tuple[list[dict], list[dict]]:
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    tables, columns = [], []
    for ws in wb.worksheets:
        values = [list(r) for r in ws.iter_rows(values_only=True)]
        for i, row in enumerate(values[:10]):            # header may sit under a title block
            kind = _kind(row)
            if kind:
                header = [str(x or "").strip() for x in row]
                recs = [dict(zip(header, r)) for r in values[i + 1:]]
                (tables if kind == "tables" else columns).extend(_norm(recs, TABLE_HEADERS if kind == "tables" else COLUMN_HEADERS))
                break
    return tables, columns


def _read_csv(path: Path) -> tuple[list[dict], list[dict]]:
    with path.open(newline="") as f:
        rd = csv.DictReader(f)
        kind = _kind(rd.fieldnames or [])
        recs = list(rd)
    if kind == "tables":
        return _norm(recs, TABLE_HEADERS), []
    if kind == "columns":
        return [], _norm(recs, COLUMN_HEADERS)
    return [], []


def _read_md(path: Path) -> tuple[list[dict], list[dict]]:
    tables, columns = [], []
    lines = path.read_text().splitlines()
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            header = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            recs, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", lines[j].strip().strip("|"))]
                recs.append(dict(zip(header, cells)))
                j += 1
            kind = _kind(header)
            if kind == "tables":
                tables += _norm(recs, TABLE_HEADERS)
            elif kind == "columns":
                columns += _norm(recs, COLUMN_HEADERS)
            i = j
        else:
            i += 1
    # a spec that names a single target table in prose ("Target table: x") may leave that column out
    m = re.search(r"target table:\s*`?(\w+)`?", path.read_text(), re.I)
    for c in columns:
        if not c.get("target_table") and m:
            c["target_table"] = m.group(1)
    return tables, columns


READERS = {".xlsx": _read_xlsx, ".csv": _read_csv, ".md": _read_md}


# ---------------- transformation compiler ----------------

def _split_args(s: str) -> list[str]:
    out, depth, cur, q = [], 0, "", False
    for ch in s:
        if ch == "'":
            q = not q
        if not q and ch == "(":
            depth += 1
        if not q and ch == ")":
            depth -= 1
        if ch == "," and depth == 0 and not q:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return out


def compile_rule(rule: str, source_columns: str) -> str:
    """Translate a transformation rule from the document into a SQL expression over the source table (alias s)."""
    r = (rule or "").strip()
    cols = [c.strip() for c in re.split(r"[,+]", source_columns or "") if c.strip()]
    if not r or r.lower() in ("direct", "direct move", "as is", "1:1", "straight move"):
        if len(cols) != 1:
            raise ValueError(f"a direct move needs exactly one source column, got {source_columns!r}")
        return f"s.{cols[0]}"
    if r.lower().startswith("system generated"):
        return ""
    if m := re.fullmatch(r"(?i)LOOKUP\(\s*(\w+)\s*,\s*(\w+)\s*->\s*(\w+)\s*\)", r):
        ref, code, value = m.groups()
        src = cols[0] if cols else code
        return f"(SELECT l.{value} FROM {ref} l WHERE l.{code} = s.{src})"
    if m := re.fullmatch(r"(?is)MAP\(\s*(\w+)\s*:(.*)\)", r):
        col, pairs = m.group(1), [p.split("=", 1) for p in _split_args(m.group(2))]
        whens = " ".join(f"WHEN '{a.strip()}' THEN '{b.strip()}'" for a, b in pairs)
        return f"CASE s.{col} {whens} END"
    expr = r
    while m := re.search(r"(?i)CONCAT\(", expr):         # CONCAT(a, b) -> (a || b), innermost-safe
        start, depth, j = m.end(), 1, m.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(expr[j], 0)
            j += 1
        expr = expr[:m.start()] + "(" + " || ".join(_split_args(expr[start:j - 1])) + ")" + expr[j:]
    # qualify bare source column names with the source alias
    for c in sorted(cols, key=len, reverse=True):
        expr = re.sub(rf"(?<![\w.']){re.escape(c)}(?![\w'])", f"s.{c}", expr)
    return expr


def _infer_role(c: dict, t: TableMap | None) -> str:
    role = (c.get("role") or "").strip().lower()
    if role in ROLES:
        return role
    rule, typ, name = (c.get("transformation") or "").lower(), (c.get("target_type") or "").upper(), c["target_column"]
    if rule.startswith("system generated"):
        return "audit"
    if t and name == t.target_key:
        return "key"
    if t and name == t.target_partition:
        return "partition"
    if typ.startswith(("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE", "MONEY")):
        return "metric"
    if typ.startswith(("DATE", "TIMESTAMP")):
        return "date"
    return "attribute"


# ---------------- entry point ----------------

def read(path: str | Path, source_con=None, target_con=None) -> Mapping:
    """Read one document or a folder of documents and return the compiled, validated mapping."""
    p = Path(path)
    files = sorted(f for f in p.iterdir() if f.suffix.lower() in READERS) if p.is_dir() else [p]
    m = Mapping(documents=[str(f) for f in files])
    raw_t, raw_c = [], []
    h = hashlib.sha256()
    for f in files:
        h.update(f.read_bytes())
        t, c = READERS[f.suffix.lower()](f)
        raw_t += t
        raw_c += c
    m.document_id = h.hexdigest()[:16]
    for t in raw_t:
        m.tables.append(TableMap(**{k: t.get(k, "") for k in TableMap.__dataclass_fields__}))
    known = {t.target_table: t for t in m.tables}
    for c in raw_c:
        t = known.get(c.get("target_table", ""))
        if not t:
            m.issues.append({"severity": "error", "where": f"{c.get('target_table')}.{c.get('target_column')}",
                             "issue": "column mapping refers to a target table with no table mapping"})
            continue
        cm = ColumnMap(target_table=c["target_table"], target_column=c["target_column"],
                       source_columns=c.get("source_columns", ""), transformation=c.get("transformation", ""),
                       target_type=c.get("target_type", ""), nullable=(c.get("nullable", "Y").upper() not in ("N", "NO", "FALSE")),
                       notes=c.get("notes", ""))
        cm.role = _infer_role(c, t)
        try:
            cm.source_expression = compile_rule(cm.transformation, cm.source_columns)
        except ValueError as e:
            m.issues.append({"severity": "error", "where": f"{cm.target_table}.{cm.target_column}", "issue": str(e)})
            continue
        m.columns.append(cm)
    _validate(m, source_con, target_con)
    return m


def _columns(con, table: str) -> set[str]:
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _validate(m: Mapping, src, tgt) -> None:
    """Check the document against both catalogs, so a bad mapping is caught before any check is generated."""
    for t in m.tables:
        where = t.target_table
        for f in ("source_key", "target_key"):
            if not getattr(t, f):
                m.issues.append({"severity": "error", "where": where, "issue": f"no {f.replace('_', ' ')} in the table mapping"})
        if (t.source_partition == "") != (t.target_partition == ""):
            m.issues.append({"severity": "error", "where": where, "issue": "partition column given on one side only"})
        if src is not None:
            scols = _columns(src, t.source_table)
            if not scols:
                m.issues.append({"severity": "error", "where": where, "issue": f"source table {t.source_table} not found"})
            for c in (t.source_key, t.source_partition):
                if c and scols and c not in scols:
                    m.issues.append({"severity": "error", "where": where, "issue": f"source column {c} not found"})
            if t.source_filter and scols:
                try:
                    src.execute(f"SELECT 1 FROM {t.source_table} s WHERE {t.source_filter} LIMIT 0")
                except Exception as e:
                    m.issues.append({"severity": "error", "where": where, "issue": f"source filter does not compile: {e}"})
        if tgt is not None:
            tcols = _columns(tgt, t.target_table)
            if not tcols:
                m.issues.append({"severity": "error", "where": where, "issue": f"target table {t.target_table} not found"})
                continue
            mapped = {c.target_column for c in m.columns_for(t.target_table)}
            for c in sorted(tcols - mapped):
                m.issues.append({"severity": "warn", "where": f"{where}.{c}", "issue": "target column is not in the mapping document"})
            for c in sorted(mapped - tcols):
                m.issues.append({"severity": "error", "where": f"{where}.{c}", "issue": "mapped column does not exist in the target table"})
    if src is not None:
        for c in m.columns:
            if not c.source_expression:
                continue
            t = m.table(c.target_table)
            try:
                src.execute(f"SELECT {c.source_expression} FROM {t.source_table} s LIMIT 0")
            except Exception as e:
                m.issues.append({"severity": "error", "where": f"{c.target_table}.{c.target_column}",
                                 "issue": f"transformation does not compile on the source: {e}"})


def summary(m: Mapping) -> dict:
    return {"document_id": m.document_id, "documents": [Path(d).name for d in m.documents],
            "pipelines": sorted({t.pipeline for t in m.tables}),
            "tables": [{"pipeline": t.pipeline, "target": t.target_table, "source": t.source_table,
                        "load_type": t.load_type, "partition": t.target_partition or "none (snapshot)",
                        "columns": {r: [c.target_column for c in m.columns_for(t.target_table) if c.role == r]
                                    for r in ("key", "metric", "attribute", "date") }} for t in m.tables],
            "issues": m.issues}


def to_json(m: Mapping) -> str:
    return json.dumps(m.to_dict(), indent=2)
