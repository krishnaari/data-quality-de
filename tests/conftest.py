import os
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="dqde-test-"))
os.environ["DQDE_DATA_DIR"] = str(_TMP)
os.environ["DQDE_SOURCE_DB"] = str(_TMP / "source.db")
os.environ["DQDE_TARGET_DB"] = str(_TMP / "warehouse.db")
os.environ["DQDE_REPORTS_DIR"] = str(_TMP / "reports")
os.environ["DQDE_LLM_BACKEND"] = "offline"


@pytest.fixture(scope="session")
def defective_run():
    from dqde import db, engine, mapping, model, pipeline, synth
    from dqde.config import MAPPINGS_DIR
    synth.build()
    pipeline.run(defects=True)
    model.build(mapping.read(MAPPINGS_DIR, db.source(), db.target()))
    return engine.run()
