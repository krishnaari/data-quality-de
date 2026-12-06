from dqde import agent, db


def _d(run, table, part):
    return [d for d in run["diagnoses"] if d["target_table"] == table and d["partition_value"] == part]


def test_extract_cutoff_found(defective_run):
    d = _d(defective_run, "fact_invoice", "2026-11-14")
    assert any("Late-arriving" in x["root_cause"] for x in d)
    keys = db.target().execute("SELECT COUNT(*) FROM dq_key_exception WHERE exception_type = 'missing_in_target'").fetchone()[0]
    assert keys > 0


def test_column_swap_found(defective_run):
    d = _d(defective_run, "fact_invoice", "2026-11-13")
    assert any("discount_cents" in x["root_cause"] and "region_code = 'S'" in x["finding"] for x in d)


def test_lookup_gap_and_duplicate_batch_found(defective_run):
    assert "SMB-PLUS" in _d(defective_run, "dim_customer", "ALL")[0]["root_cause"]
    assert "payment_fact_load-20261115-02" in _d(defective_run, "fact_payment", "2026-11-15")[0]["recommended_action"]


def test_agent_offline_plan(defective_run):
    r = agent.run("Validate all pipelines")
    assert r.tools_called[:3] == ["read_mapping_document", "build_validation_model", "run_reconciliation"]
    assert "INCOMPLETE" in r.answer and "DUPLICATED" in r.answer

