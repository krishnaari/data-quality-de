from dqde import db, engine


def test_validation_model_is_stored_in_the_database(defective_run):
    con = db.target()
    types = dict(con.execute("SELECT check_type, COUNT(*) FROM dq_validation_check WHERE is_active = 1 GROUP BY 1").fetchall())
    assert types["ROW_COUNT"] == 3 and types["SUM"] == 6 and types["KEY_DISTINCT"] == 3
    sql = con.execute("SELECT source_sql FROM dq_validation_check WHERE check_id = 'fact_invoice.SUM.gross_amount'").fetchone()[0]
    assert "status <> 'TEST'" in sql and "gross_amount_cents / 100.0" in sql and "GROUP BY 1" in sql


def test_completeness_classification(defective_run):
    st = {(c["target_table"], c["partition_value"]): c["completeness_status"] for c in defective_run["completeness"]}
    assert st[("fact_invoice", "2026-11-14")] == "INCOMPLETE"
    assert st[("fact_invoice", "2026-11-12")] == "INACCURATE"
    assert st[("fact_invoice", "2026-11-10")] == "COMPLETE"
    assert st[("fact_payment", "2026-11-15")] == "DUPLICATED"
    assert st[("dim_customer", "ALL")] == "INACCURATE"


def test_counts_sums_and_distincts_compared(defective_run):
    r = {(x["check_id"], x["partition_value"]): x for x in defective_run["results"]}
    rc = r[("fact_invoice.ROW_COUNT", "2026-11-14")]
    assert rc["target_value"] < rc["source_value"]
    assert r[("fact_payment.SUM.amount", "2026-11-15")]["difference_pct"] == 100.0
    seg = r[("dim_customer.COUNT_DISTINCT.segment_name", "ALL")]
    assert (seg["source_value"], seg["target_value"]) == (4, 3)


def test_results_persisted_and_latest_view(defective_run):
    con = db.target()
    n = con.execute("SELECT COUNT(*) FROM v_latest_completeness").fetchone()[0]
    assert n == 15                     # 1 snapshot + 7 + 7 business dates
    assert engine.latest_run(con)["run_id"]
