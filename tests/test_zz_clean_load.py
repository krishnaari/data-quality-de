"""Runs last: reloads the warehouse without the planted defects; nothing may fail."""
from dqde import db, engine, mapping, model, pipeline
from dqde.config import MAPPINGS_DIR


def test_clean_load_passes():
    pipeline.run(defects=False)
    model.build(mapping.read(MAPPINGS_DIR, db.source(), db.target()))
    r = engine.run()
    assert r["status"] == "PASSED" and not r["diagnoses"]
