"""Evaluation harness for the Data Quality Agent.

    python -m dqde.evals.run      # scorecard, reports/eval_report.json, exit 1 below the gate

Recall: every planted pipeline defect is detected, classified (INCOMPLETE, DUPLICATED, INACCURATE)
and given the right root cause. Precision: clean partitions, correct transformations and a clean
load raise nothing. Document checks: a broken mapping document is rejected with the right issues.
"""
from __future__ import annotations

import json
import sys

import yaml

from .. import db, engine, mapping, model, pipeline, synth
from ..config import MAPPINGS_DIR, REPORTS_DIR, ROOT

CASES = ROOT / "evals" / "cases.yaml"


def _status(run, table, part):
    return next((c["completeness_status"] for c in run["completeness"]
                 if c["target_table"] == table and c["partition_value"] == part), None)


def _defect(run, c) -> tuple[bool, str]:
    parts = c.get("partitions") or [c["partition"]]
    notes, ok = [], True
    for p in parts:
        st = _status(run, c["table"], p)
        if c["expect_status"] == "INACCURATE" and st not in ("INACCURATE", "INCOMPLETE"):
            ok = False
        elif c["expect_status"] != "INACCURATE" and st != c["expect_status"]:
            ok = False
        ds = [d for d in run["diagnoses"] if d["target_table"] == c["table"] and d["partition_value"] == p]
        hit = [d for d in ds if c["expect_root_cause"] in d["root_cause"]
               and c.get("expect_finding", "") in d["finding"]]
        ok &= bool(hit)
        notes.append(f"{p}:{st}{'' if hit else ' (no matching diagnosis)'}")
    return ok, "; ".join(notes)


def run_all() -> dict:
    spec = yaml.safe_load(CASES.read_text())
    results = []

    def add(group, cid, fn):
        try:
            ok, detail = fn()
        except Exception as e:  # a crash is a failed case
            ok, detail = False, f"error: {type(e).__name__}: {e}"
        results.append({"group": group, "id": cid, "passed": bool(ok), "detail": detail})

    # defective load
    synth.build()
    pipeline.run(defects=True)
    model.build(mapping.read(MAPPINGS_DIR, db.source(), db.target()))
    run = engine.run()
    for c in spec["defects"]:
        add("recall", c["id"], lambda c=c: _defect(run, c))
    for c in spec["precision"]:
        if "expect_complete" in c:
            def f(c=c):
                bad = [f"{e['table']} {p}: {_status(run, e['table'], p)}" for e in c["expect_complete"] for p in e["partitions"]
                       if _status(run, e["table"], p) != "COMPLETE"]
                return not bad, "; ".join(bad) or "all complete"
            add("precision", c["id"], f)
        elif "expect_pass_check" in c:
            def f(c=c):
                rs = [r for r in run["results"] if r["check_id"] == c["expect_pass_check"]
                      and (not c.get("partition") or r["partition_value"] == c["partition"])]
                return bool(rs) and all(r["status"] == "pass" for r in rs), f"{len(rs)} results"
            add("precision", c["id"], f)
    for c in spec["document"]:
        def f(c=c):
            m = mapping.read(ROOT / c["path"], db.source(), db.target())
            text = json.dumps(m.issues)
            missing = [i for i in c["expect_issues"] if i not in text]
            built = model.build(m)
            return not missing and not built["built"], f"issues found={len(m.issues)}, missing={missing}"
        add("document", c["id"], f)
    # clean load: nothing may fail
    for c in spec["precision"]:
        if c.get("clean_run"):
            def f():
                pipeline.run(defects=False)
                model.build(mapping.read(MAPPINGS_DIR, db.source(), db.target()))
                r = engine.run()
                return r["status"] == "PASSED", f"{r['status']}: {r['failed']} failed, {r['warned']} warnings"
            add("precision", c["id"], f)
    score = sum(r["passed"] for r in results) / len(results)
    return {"score": round(score, 3), "gate": spec["gate"], "passed": score >= spec["gate"]["min_score"], "cases": results}


def main() -> int:
    rep = run_all()
    for r in rep["cases"]:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['group']:<9} {r['id']:<38} {r['detail'][:110]}")
    print(f"\nScore {rep['score']:.0%} (gate {rep['gate']['min_score']:.0%}): {'PASSED' if rep['passed'] else 'FAILED'}")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "eval_report.json").write_text(json.dumps(rep, indent=2))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
