"""The Data Quality Agent: an AWS Bedrock tool-calling agent built with LangChain.

It reads the source-to-target mapping document, builds the validation model in the cloud
database, reconciles each pipeline's target against its source, reports completeness and
explains failures with a recommended fix.

With DQDE_LLM_BACKEND=bedrock a Bedrock foundation model decides which tools to call. The default
offline mode runs a deterministic plan over the same tools, so CI needs no AWS account.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from langchain_core.tools import tool

from . import db, engine, mapping, model, report
from .config import MAPPINGS_DIR, llm_backend
from .llm import run_bedrock_agent

SYSTEM_PROMPT = """You are the Data Quality Agent for data engineering. You validate that pipelines loaded the cloud
database completely and correctly, using the source-to-target mapping document as the contract.
Steps: read the mapping document and report any problems in it; build the validation model; run the
reconciliation for the business dates asked about; report completeness per pipeline and business date;
for anything not COMPLETE, explain the root cause and the corrective action with its owner, using the
diagnosis tools. Quote numbers from tool results only. Never claim a load is complete unless the
reconciliation says COMPLETE."""


# ---------------- tools ----------------

@tool
def read_mapping_document(path: str = "") -> dict:
    """Read a source-to-target mapping document (.xlsx, .csv, .md, or a folder of them). Returns the pipelines,
    tables, key/metric/attribute columns and any problems found in the document against both databases."""
    m = mapping.read(path or MAPPINGS_DIR, db.source(), db.target())
    return mapping.summary(m)


@tool
def build_validation_model(path: str = "") -> dict:
    """Build or update the validation model in the cloud database from the mapping document:
    row counts, key completeness, duplicate keys, sums of metrics, distinct counts and NULL counts."""
    m = mapping.read(path or MAPPINGS_DIR, db.source(), db.target())
    return model.build(m)


@tool
def run_reconciliation(start_date: str = "", end_date: str = "", pipelines: list[str] | None = None) -> dict:
    """Reconcile target tables with their source for a range of business dates (YYYY-MM-DD).
    Returns overall status and completeness per pipeline; failures are diagnosed automatically."""
    r = engine.run(start_date or None, end_date or None, pipelines or None)
    if "error" in r:
        return r
    report.write(r)
    return {"run_id": r["run_id"], "status": r["status"], "checks_run": r["checks_run"], "failed": r["failed"],
            "warned": r["warned"], "pipelines": engine.pipeline_status(r)}


@tool
def get_completeness_status(target_table: str = "") -> list[dict]:
    """Completeness per table and business date from the latest run: COMPLETE, COMPLETE_WITH_WARNINGS,
    INCOMPLETE (rows missing), DUPLICATED, EXTRA_ROWS or INACCURATE (counts match, values do not)."""
    run = engine.latest_run()
    if not run:
        return [{"error": "no reconciliation has run yet"}]
    return [{k: c[k] for k in ("target_table", "partition_value", "completeness_status", "source_rows", "target_rows",
                               "failed_checks")}
            for c in run["completeness"] if not target_table or c["target_table"] == target_table]


@tool
def explain_failure(target_table: str, partition_value: str = "") -> list[dict]:
    """Root cause, evidence and recommended corrective action (with owner) for a failed table and business date."""
    run = engine.latest_run()
    if not run:
        return [{"error": "no reconciliation has run yet"}]
    found = [d for d in run["diagnoses"] if d["target_table"] == target_table
             and (not partition_value or d["partition_value"] == partition_value)]
    return found or [{"target_table": target_table, "partition_value": partition_value, "finding": "no failure recorded"}]


@tool
def list_key_exceptions(target_table: str, partition_value: str, exception_type: str = "missing_in_target",
                        limit: int = 20) -> dict:
    """Business keys behind a failure: missing_in_target, extra_in_target or duplicate_in_target."""
    con = db.target()
    run = engine.latest_run(con)
    keys = [r[0] for r in con.execute("SELECT key_value FROM dq_key_exception WHERE run_id = ? AND target_table = ? "
                                      "AND partition_value = ? AND exception_type = ? ORDER BY key_value LIMIT ?",
                                      (run["run_id"], target_table, partition_value, exception_type, limit))]
    total = con.execute("SELECT COUNT(*) FROM dq_key_exception WHERE run_id = ? AND target_table = ? AND partition_value = ? "
                        "AND exception_type = ?", (run["run_id"], target_table, partition_value, exception_type)).fetchone()[0]
    return {"exception_type": exception_type, "total": total, "keys": keys}


TOOLS = [read_mapping_document, build_validation_model, run_reconciliation, get_completeness_status,
         explain_failure, list_key_exceptions]


# ---------------- offline planner ----------------

@dataclass
class AgentResult:
    answer: str
    tools_called: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)
    backend: str = "offline"


def run(request: str = "Validate all pipelines", document: str = "", start_date: str = "", end_date: str = "",
        pipelines: list[str] | None = None) -> AgentResult:
    if llm_backend() == "bedrock":
        ctx = json.dumps({"document": document or str(MAPPINGS_DIR), "start_date": start_date, "end_date": end_date,
                          "pipelines": pipelines})
        answer, called = run_bedrock_agent(SYSTEM_PROMPT, TOOLS, f"{request}\nContext: {ctx}")
        return AgentResult(answer, called, backend="bedrock")
    called: list[str] = []

    def call(t, **kw):
        called.append(t.name)
        return t.invoke(kw)

    doc = call(read_mapping_document, path=document)
    lines = [f"Read {', '.join(doc['documents'])}: {len(doc['tables'])} target tables in "
             f"{len(doc['pipelines'])} pipelines."]
    errors = [i for i in doc["issues"] if i["severity"] == "error"]
    for i in doc["issues"]:
        lines.append(f"- Document {i['severity']}: {i['where']}: {i['issue']}")
    if errors:
        lines.append("Fix the document errors above before validating.")
        return AgentResult("\n".join(lines), called, {"document": doc})
    built = call(build_validation_model, path=document)
    lines.append(f"Validation model: {built['checks']} checks (" + ", ".join(f"{v} {k}" for k, v in built["by_type"].items()) + ").")
    rec = call(run_reconciliation, start_date=start_date, end_date=end_date, pipelines=pipelines)
    lines.append(f"Reconciliation {rec['status']}: {rec['checks_run']} comparisons, {rec['failed']} failed, {rec['warned']} warnings.")
    diagnoses = []
    for p in rec["pipelines"]:
        lines.append(f"- {p['pipeline']} → {p['target_table']}: {p['status']}"
                     + (f" ({', '.join(p['failed_partitions'])})" if p["failed_partitions"] else ""))
        if p["status"] not in ("COMPLETE", "COMPLETE_WITH_WARNINGS"):
            ds = call(explain_failure, target_table=p["target_table"])
            diagnoses += ds
            seen = set()
            for d in ds:
                if d["root_cause"] in seen:
                    continue
                seen.add(d["root_cause"])
                same = [x["partition_value"] for x in ds if x["root_cause"] == d["root_cause"]]
                lines.append(f"  Root cause ({', '.join(same)}): {d['root_cause']}")
                lines.append(f"  Action ({d['owner']}): {d['recommended_action']}")
    return AgentResult("\n".join(lines), called, {"document": doc, "model": built, "reconciliation": rec,
                                                   "diagnoses": diagnoses})
