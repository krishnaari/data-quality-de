"""The three ETL pipelines that load the cloud database from the source system.

They are written independently of the mapping document, the way real pipelines are,
so the Data Quality Agent's checks are a genuine second implementation of the mapping.

With defects=True (the default for the demo) four realistic production bugs are planted:

  1. invoice_fact_load   2026-11-14: the extract ran at 23:00, so invoices created after the cutoff never loaded.
  2. invoice_fact_load   from 2026-11-12, region S: tax_amount is taken from the discount column.
  3. customer_dim_load   a stale segment lookup cache has no 'SMB-PLUS', so those customers get a NULL segment.
  4. payment_fact_load   2026-11-15: the batch was retried after a timeout and appended twice.

The email transformation (trim + lower case) and the TEST-record filter are correct; the
agent must not flag them.
"""
from __future__ import annotations

from datetime import datetime

from . import db
from .config import BUSINESS_DATES

REGION = {"E": "East", "W": "West", "N": "North", "S": "South"}
METHOD = {"CARD": "Card", "ACH": "Bank transfer", "CASH": "Cash", "WALL": "Digital wallet"}
LOADED_AT = "2026-11-17 02:00:00"


def _batch(tgt, pipeline: str, bd: str | None, rows: int, n: int = 1) -> str:
    bid = f"{pipeline}-{(bd or 'full').replace('-', '')}-{n:02d}"
    tgt.execute("INSERT INTO etl_batch_log VALUES (?,?,?,?,?,?)",
                (bid, pipeline, bd, rows, datetime.now().isoformat(sep=" ", timespec="seconds"), "SUCCESS"))
    return bid


def load_customers(src, tgt, defects: bool) -> int:
    segments = dict(src.execute("SELECT segment_code, segment_name FROM ref_segment").fetchall())
    if defects:
        segments.pop("SMB-PLUS")                      # defect 3: stale lookup cache
    rows = src.execute("SELECT * FROM crm_customer WHERE status <> 'TEST' ORDER BY customer_id").fetchall()
    bid = _batch(tgt, "customer_dim_load", None, len(rows))
    tgt.executemany("INSERT INTO dim_customer (customer_id, full_name, email, segment_name, region, is_active, batch_id, loaded_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    [(r["customer_id"], f"{r['first_name'].strip()} {r['last_name'].strip()}",
                      r["email"].strip().lower() if r["email"] else None, segments.get(r["segment_code"]),
                      REGION[r["region_code"]], 1 if r["status"] == "ACTIVE" else 0, bid, LOADED_AT) for r in rows])
    return len(rows)


def load_invoices(src, tgt, bd: str, defects: bool) -> int:
    sql = "SELECT * FROM billing_invoice WHERE business_date = ? AND status <> 'TEST'"
    params: tuple = (bd,)
    if defects and bd == "2026-11-14":
        sql += " AND created_at < ?"                  # defect 1: extract cutoff at 23:00
        params += ("2026-11-14 23:00:00",)
    rows = src.execute(sql, params).fetchall()
    bid = _batch(tgt, "invoice_fact_load", bd, len(rows))
    out = []
    for r in rows:
        tax = r["tax_cents"]
        if defects and r["region_code"] == "S" and bd >= "2026-11-12":
            tax = r["discount_cents"]                 # defect 2: wrong source column
        g, d = r["gross_amount_cents"] / 100, r["discount_cents"] / 100
        out.append((r["invoice_id"], r["customer_id"], r["invoice_date"], r["business_date"], r["currency"],
                    REGION[r["region_code"]], r["status"], g, d, tax / 100,
                    round((r["gross_amount_cents"] - r["discount_cents"] + r["tax_cents"]) / 100, 2), bid, LOADED_AT))
    tgt.executemany("INSERT INTO fact_invoice VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", out)
    return len(out)


def load_payments(src, tgt, bd: str, defects: bool) -> int:
    rows = src.execute("SELECT * FROM billing_payment WHERE business_date = ?", (bd,)).fetchall()
    attempts = 2 if defects and bd == "2026-11-15" else 1   # defect 4: retried batch appended twice
    for n in range(1, attempts + 1):
        bid = _batch(tgt, "payment_fact_load", bd, len(rows), n)
        tgt.executemany("INSERT INTO fact_payment VALUES (?,?,?,?,?,?,?,?,?)",
                        [(r["payment_id"], r["invoice_id"], r["customer_id"], r["paid_at"][:10], r["business_date"],
                          r["amount_cents"] / 100, METHOD[r["method_code"]], bid, LOADED_AT) for r in rows])
    return len(rows) * attempts


def run(defects: bool = True) -> dict[str, int]:
    src, tgt = db.source(), db.target(create=True)
    counts = {"dim_customer": load_customers(src, tgt, defects), "fact_invoice": 0, "fact_payment": 0}
    for bd in BUSINESS_DATES:
        counts["fact_invoice"] += load_invoices(src, tgt, bd, defects)
        counts["fact_payment"] += load_payments(src, tgt, bd, defects)
    tgt.commit()
    return counts
