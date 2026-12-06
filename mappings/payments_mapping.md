# Payments: source-to-target mapping

| | |
|---|---|
| Pipeline | `payment_fact_load` |
| Source | Billing system, table `billing_payment` |
| Target table: `fact_payment` | Cloud database, analytics schema |
| Load | Incremental, one batch per business date |
| Owner | Data Engineering |

Payments are loaded once per business date. Amounts move from cents to currency units, and payment
method codes are replaced with their business names. Every source payment must appear exactly once in the target.

## Table mapping

| Pipeline | Target Table | Source Table | Source Filter | Load Type | Business Key (Source) | Business Key (Target) | Partition Column (Source) | Partition Column (Target) |
|---|---|---|---|---|---|---|---|---|
| payment_fact_load | fact_payment | billing_payment | | incremental | payment_id | payment_id | business_date | business_date |

## Column mapping

| Target Column | Target Data Type | Nullable | Source Column(s) | Transformation Rule | Check Role | Notes |
|---|---|---|---|---|---|---|
| payment_id | INTEGER | N | payment_id | Direct | Key | One row per payment |
| invoice_id | INTEGER | N | invoice_id | Direct | Attribute | |
| customer_id | INTEGER | N | customer_id | Direct | Attribute | |
| payment_date | DATE | N | paid_at | DATE(paid_at) | Date | Calendar date of the payment |
| business_date | DATE | N | business_date | Direct | Partition | |
| amount | DECIMAL(12,2) | N | amount_cents | amount_cents / 100.0 | Metric | Cents to currency units |
| payment_method | VARCHAR(20) | N | method_code | MAP(method_code: CARD=Card, ACH=Bank transfer, CASH=Cash, WALL=Digital wallet) | Attribute | |
| batch_id | VARCHAR(40) | N | | System generated | Audit | |
| loaded_at | TIMESTAMP | N | | System generated | Audit | |
