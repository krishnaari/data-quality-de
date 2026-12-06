"""Reconciliation report (Markdown and JSON) for a validation run."""
from __future__ import annotations

import json
from pathlib import Path

from .config import REPORTS_DIR
from .engine import pipeline_status

ICON = {"COMPLETE": "✅", "COMPLETE_WITH_WARNINGS": "⚠️", "INCOMPLETE": "❌", "DUPLICATED": "❌", "EXTRA_ROWS": "❌",
        "INACCURATE": "❌", "pass": "✅", "warn": "⚠️", "fail": "❌"}


def _n(v) -> str:
    if v is None:
        return "–"
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def markdown(run: dict) -> str:
    out = [f"# Pipeline reconciliation report",
           "",
           f"Run `{run['run_id']}` · business dates {run['start_date']} to {run['end_date']} · "
           f"{run['checks_run']} comparisons · **{run['status']}** ({run['failed']} failed, {run['warned']} warnings)",
           "", "## Completeness by pipeline", "",
           "| Pipeline | Target table | Status | Partitions | Failed partitions |", "|---|---|---|---|---|"]
    for p in pipeline_status(run):
        out.append(f"| {p['pipeline']} | {p['target_table']} | {ICON[p['status']]} {p['status']} | {p['partitions']} | "
                   f"{', '.join(p['failed_partitions']) or '–'} |")
    parts = sorted({c["partition_value"] for c in run["completeness"]})
    tables = sorted({c["target_table"] for c in run["completeness"]})
    out += ["", "## Completeness by business date", "", "| Target table | " + " | ".join(parts) + " |",
            "|---|" + "---|" * len(parts)]
    grid = {(c["target_table"], c["partition_value"]): c for c in run["completeness"]}
    for t in tables:
        out.append(f"| {t} | " + " | ".join(
            (ICON[grid[(t, p)]["completeness_status"]] + f" {_n(grid[(t, p)]['target_rows'])}/{_n(grid[(t, p)]['source_rows'])}")
            if (t, p) in grid else "" for p in parts) + " |")
    out += ["", "Cells show target rows / source rows.", "", "## Failed comparisons", "",
            "| Check | Business date | Source | Target | Difference | Status |", "|---|---|---|---|---|---|"]
    for r in sorted((r for r in run["results"] if r["status"] != "pass"), key=lambda r: (r["check_id"], r["partition_value"])):
        out.append(f"| `{r['check_id']}` | {r['partition_value']} | {_n(r['source_value'])} | {_n(r['target_value'])} | "
                   f"{_n(r['difference'])}" + (f" ({r['difference_pct']:+.2f}%)" if r["difference_pct"] is not None else "")
                   + f" | {ICON[r['status']]} {r['status']} |")
    if run["diagnoses"]:
        out += ["", "## Root cause and corrective action", ""]
        for d in run["diagnoses"]:
            out += [f"### {d['target_table']} · {d['partition_value']}", "",
                    f"- **Finding:** {d['finding']}", f"- **Root cause:** {d['root_cause']}",
                    f"- **Action:** {d['recommended_action']}", f"- **Owner:** {d['owner']}", ""]
    return "\n".join(out) + "\n"


def write(run: dict, path: Path | None = None) -> Path:
    path = path or REPORTS_DIR / "reconciliation_report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown(run))
    path.with_suffix(".json").write_text(json.dumps({k: v for k, v in run.items()}, indent=2, default=str))
    return path
