"""Command line: `dqde <command>`."""
from __future__ import annotations

import argparse
import json
import sys

from . import agent, db, engine, mapping, model, pipeline, report, synth
from .config import MAPPINGS_DIR


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dqde", description="Data Quality Agent: source-to-target reconciliation for data pipelines.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init", help="create the synthetic source system and run the three pipelines into the cloud database")
    s.add_argument("--clean", action="store_true", help="run the pipelines without the planted defects")
    s = sub.add_parser("read", help="read and check a mapping document")
    s.add_argument("document", nargs="?", default=str(MAPPINGS_DIR))
    s = sub.add_parser("build", help="build the validation model in the database from the mapping document")
    s.add_argument("document", nargs="?", default=str(MAPPINGS_DIR))
    s = sub.add_parser("validate", help="reconcile targets with sources and write the report")
    s.add_argument("--start", default=None)
    s.add_argument("--end", default=None)
    s.add_argument("--pipeline", action="append", dest="pipelines")
    s.add_argument("--fail-on-incomplete", action="store_true", help="exit 1 unless every pipeline is COMPLETE (pipeline gate)")
    sub.add_parser("status", help="completeness from the latest run")
    s = sub.add_parser("agent", help="ask the Data Quality Agent (reads the document, builds, validates and explains)")
    s.add_argument("request", nargs="?", default="Validate all pipelines and explain any failures")
    s.add_argument("--document", default="")
    s.add_argument("--start", default="")
    s.add_argument("--end", default="")
    s.add_argument("--pipeline", action="append", dest="pipelines")
    a = p.parse_args(argv)

    if a.cmd == "init":
        print(json.dumps({"source": synth.build(), "target": pipeline.run(defects=not a.clean)}, indent=2))
    elif a.cmd == "read":
        print(json.dumps(mapping.summary(mapping.read(a.document, db.source(), db.target())), indent=2))
    elif a.cmd == "build":
        print(json.dumps(model.build(mapping.read(a.document, db.source(), db.target())), indent=2))
    elif a.cmd == "validate":
        r = engine.run(a.start, a.end, a.pipelines)
        if "error" in r:
            print(r["error"])
            return 2
        path = report.write(r)
        for ps in engine.pipeline_status(r):
            print(f"{ps['pipeline']:<20} {ps['target_table']:<14} {ps['status']:<24} {', '.join(ps['failed_partitions'])}")
        print(f"\n{r['status']}: {r['checks_run']} comparisons, {r['failed']} failed, {r['warned']} warnings. Report: {path}")
        if a.fail_on_incomplete and any(ps["status"] not in ("COMPLETE", "COMPLETE_WITH_WARNINGS") for ps in engine.pipeline_status(r)):
            return 1
    elif a.cmd == "status":
        run = engine.latest_run()
        if not run:
            print("no reconciliation has run yet")
            return 2
        for c in run["completeness"]:
            print(f"{c['target_table']:<14} {c['partition_value']:<11} {c['completeness_status']:<24} "
                  f"{c['target_rows']}/{c['source_rows']} rows")
    elif a.cmd == "agent":
        r = agent.run(a.request, a.document, a.start, a.end, a.pipelines)
        print(r.answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
