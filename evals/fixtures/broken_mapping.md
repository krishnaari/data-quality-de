# Payments mapping (draft with mistakes, used by the evals)

## Table mapping

| Pipeline | Target Table | Source Table | Source Filter | Load Type | Business Key (Source) | Business Key (Target) | Partition Column (Source) | Partition Column (Target) |
|---|---|---|---|---|---|---|---|---|
| payment_fact_load | fact_payment | billing_payment | stauts = 'OK' | incremental | payment_id | | business_date | business_date |

## Column mapping

| Target Table | Target Column | Target Data Type | Nullable | Source Column(s) | Transformation Rule | Check Role |
|---|---|---|---|---|---|---|
| fact_payment | payment_id | INTEGER | N | payment_id | Direct | Key |
| fact_payment | amount | DECIMAL(12,2) | N | amount_cent | amount_cent / 100.0 | Metric |
| fact_payment | payment_channel | VARCHAR(20) | N | method_code | Direct | Attribute |
