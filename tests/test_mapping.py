import pytest

from dqde import db, mapping
from dqde.config import MAPPINGS_DIR, ROOT


@pytest.mark.parametrize("rule, cols, expected", [
    ("Direct", "customer_id", "s.customer_id"),
    ("gross_amount_cents / 100.0", "gross_amount_cents", "s.gross_amount_cents / 100.0"),
    ("CONCAT(TRIM(first_name), ' ', TRIM(last_name))", "first_name, last_name", "(TRIM(s.first_name) || ' ' || TRIM(s.last_name))"),
    ("LOOKUP(ref_segment, segment_code -> segment_name)", "segment_code",
     "(SELECT l.segment_name FROM ref_segment l WHERE l.segment_code = s.segment_code)"),
    ("MAP(region_code: E=East, W=West)", "region_code", "CASE s.region_code WHEN 'E' THEN 'East' WHEN 'W' THEN 'West' END"),
    ("System generated", "", ""),
])
def test_compile_rule(rule, cols, expected):
    assert mapping.compile_rule(rule, cols) == expected


def test_reads_workbook_and_markdown_together(defective_run):
    m = mapping.read(MAPPINGS_DIR, db.source(), db.target())
    assert {t.target_table for t in m.tables} == {"dim_customer", "fact_invoice", "fact_payment"}
    assert not m.issues
    roles = {(c.target_table, c.target_column): c.role for c in m.columns}
    assert roles[("fact_invoice", "invoice_id")] == "key"            # inferred from the table mapping
    assert roles[("fact_invoice", "gross_amount")] == "metric"       # inferred from DECIMAL type
    assert roles[("fact_payment", "payment_method")] == "attribute"  # from the Markdown spec


def test_broken_document_is_rejected(defective_run):
    m = mapping.read(ROOT / "evals/fixtures/broken_mapping.md", db.source(), db.target())
    text = " ".join(i["issue"] for i in m.issues)
    assert "no target key" in text and "does not compile" in text and "does not exist in the target" in text
