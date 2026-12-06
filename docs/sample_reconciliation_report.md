# Pipeline reconciliation report

Run `<run id>` · business dates 2026-11-10 to 2026-11-16 · 251 comparisons · **FAILED** (15 failed, 1 warnings)

## Completeness by pipeline

| Pipeline | Target table | Status | Partitions | Failed partitions |
|---|---|---|---|---|
| customer_dim_load | dim_customer | ❌ INACCURATE | 1 | full table (INACCURATE) |
| invoice_fact_load | fact_invoice | ❌ INCOMPLETE | 7 | 2026-11-12 (INACCURATE), 2026-11-13 (INACCURATE), 2026-11-14 (INCOMPLETE), 2026-11-15 (INACCURATE), 2026-11-16 (INACCURATE) |
| payment_fact_load | fact_payment | ❌ DUPLICATED | 7 | 2026-11-15 (DUPLICATED) |

## Completeness by business date

| Target table | 2026-11-10 | 2026-11-11 | 2026-11-12 | 2026-11-13 | 2026-11-14 | 2026-11-15 | 2026-11-16 | ALL |
|---|---|---|---|---|---|---|---|---|
| dim_customer |  |  |  |  |  |  |  | ❌ 2,390/2,390 |
| fact_invoice | ✅ 416/416 | ✅ 399/399 | ❌ 398/398 | ❌ 427/427 | ❌ 389/402 | ❌ 437/437 | ❌ 434/434 |  |
| fact_payment | ✅ 306/306 | ✅ 267/267 | ✅ 294/294 | ✅ 301/301 | ✅ 283/283 | ❌ 608/304 | ✅ 303/303 |  |

Cells show target rows / source rows.

## Failed comparisons

| Check | Business date | Source | Target | Difference | Status |
|---|---|---|---|---|---|
| `dim_customer.COUNT_DISTINCT.segment_name` | ALL | 4 | 3 | -1 (-25.00%) | ❌ fail |
| `dim_customer.NULL_COUNT.segment_name` | ALL | 0 | 198 | 198 | ⚠️ warn |
| `fact_invoice.COUNT_DISTINCT.customer_id` | 2026-11-14 | 372 | 363 | -9 (-2.42%) | ❌ fail |
| `fact_invoice.KEY_DISTINCT.invoice_id` | 2026-11-14 | 402 | 389 | -13 (-3.23%) | ❌ fail |
| `fact_invoice.ROW_COUNT` | 2026-11-14 | 402 | 389 | -13 (-3.23%) | ❌ fail |
| `fact_invoice.SUM.discount_amount` | 2026-11-14 | 1,850 | 1,760 | -90 (-4.86%) | ❌ fail |
| `fact_invoice.SUM.gross_amount` | 2026-11-14 | 47,848.23 | 46,428.57 | -1,419.66 (-2.97%) | ❌ fail |
| `fact_invoice.SUM.net_amount` | 2026-11-14 | 49,218.13 | 47,795.40 | -1,422.73 (-2.89%) | ❌ fail |
| `fact_invoice.SUM.tax_amount` | 2026-11-12 | 3,269.06 | 2,820.57 | -448.49 (-13.72%) | ❌ fail |
| `fact_invoice.SUM.tax_amount` | 2026-11-13 | 3,497.15 | 3,131.21 | -365.94 (-10.46%) | ❌ fail |
| `fact_invoice.SUM.tax_amount` | 2026-11-14 | 3,219.90 | 2,773.39 | -446.51 (-13.87%) | ❌ fail |
| `fact_invoice.SUM.tax_amount` | 2026-11-15 | 3,626.43 | 3,177.84 | -448.59 (-12.37%) | ❌ fail |
| `fact_invoice.SUM.tax_amount` | 2026-11-16 | 3,591.80 | 3,155.41 | -436.39 (-12.15%) | ❌ fail |
| `fact_payment.DUPLICATE_KEYS.payment_id` | 2026-11-15 | – | 304 | 304 | ❌ fail |
| `fact_payment.ROW_COUNT` | 2026-11-15 | 304 | 608 | 304 (+100.00%) | ❌ fail |
| `fact_payment.SUM.amount` | 2026-11-15 | 36,699.82 | 73,399.64 | 36,699.82 (+100.00%) | ❌ fail |

## Root cause and corrective action

### dim_customer · ALL

- **Finding:** segment_name differs on 198 of 2390 matched rows. Most common: source value Small Business Plus (code SMB-PLUS) became NULL in the target on 198 rows.
- **Root cause:** The pipeline's lookup for segment_name has no entry for SMB-PLUS, so those rows load as NULL.
- **Action:** Refresh the pipeline's lookup from the reference table, map unmatched codes to an 'Unknown' member instead of NULL, and alert on unmatched codes. Then reload the table.
- **Owner:** Data engineering, with the reference data steward

### fact_invoice · 2026-11-12

- **Finding:** tax_amount differs on 106 of 398 matched rows for 2026-11-12. Those rows share: 106 of 106 have region_code = 'S' (vs 0% of correct rows). On those rows the target value equals the source mapping for discount_amount (discount_cents / 100.0), not 'tax_cents / 100.0'.
- **Root cause:** Mapping error in the pipeline: tax_amount is populated from discount_cents (the source of discount_amount) instead of tax_cents when region_code = 'S'.
- **Action:** Fix the pipeline to load tax_amount as 'tax_cents / 100.0' as the mapping document specifies, then reprocess every affected business date and re-run this validation.
- **Owner:** Data engineering

### fact_invoice · 2026-11-13

- **Finding:** tax_amount differs on 100 of 427 matched rows for 2026-11-13. Those rows share: 100 of 100 have region_code = 'S' (vs 0% of correct rows). On those rows the target value equals the source mapping for discount_amount (discount_cents / 100.0), not 'tax_cents / 100.0'.
- **Root cause:** Mapping error in the pipeline: tax_amount is populated from discount_cents (the source of discount_amount) instead of tax_cents when region_code = 'S'.
- **Action:** Fix the pipeline to load tax_amount as 'tax_cents / 100.0' as the mapping document specifies, then reprocess every affected business date and re-run this validation.
- **Owner:** Data engineering

### fact_invoice · 2026-11-14

- **Finding:** 13 of 402 source rows are missing from fact_invoice for 2026-11-14. The missing rows share: every one of them has created_at after 22:59, later than any loaded row (missing rows from 23:03 to 23:56).
- **Root cause:** Late-arriving rows: the extract ran before the source finished writing the business date, so rows created after the cutoff were never loaded.
- **Action:** Reload fact_invoice for 2026-11-14. Change the extract to wait for the source's end-of-day marker, or use a created_at watermark with an overlap window, and keep this reconciliation as a gate before publishing.
- **Owner:** Data engineering

### fact_invoice · 2026-11-14

- **Finding:** tax_amount differs on 103 of 389 matched rows for 2026-11-14. Those rows share: 103 of 103 have region_code = 'S' (vs 0% of correct rows). On those rows the target value equals the source mapping for discount_amount (discount_cents / 100.0), not 'tax_cents / 100.0'.
- **Root cause:** Mapping error in the pipeline: tax_amount is populated from discount_cents (the source of discount_amount) instead of tax_cents when region_code = 'S'.
- **Action:** Fix the pipeline to load tax_amount as 'tax_cents / 100.0' as the mapping document specifies, then reprocess every affected business date and re-run this validation.
- **Owner:** Data engineering

### fact_invoice · 2026-11-15

- **Finding:** tax_amount differs on 120 of 437 matched rows for 2026-11-15. Those rows share: 120 of 120 have region_code = 'S' (vs 0% of correct rows). On those rows the target value equals the source mapping for discount_amount (discount_cents / 100.0), not 'tax_cents / 100.0'.
- **Root cause:** Mapping error in the pipeline: tax_amount is populated from discount_cents (the source of discount_amount) instead of tax_cents when region_code = 'S'.
- **Action:** Fix the pipeline to load tax_amount as 'tax_cents / 100.0' as the mapping document specifies, then reprocess every affected business date and re-run this validation.
- **Owner:** Data engineering

### fact_invoice · 2026-11-16

- **Finding:** tax_amount differs on 124 of 434 matched rows for 2026-11-16. Those rows share: 124 of 124 have region_code = 'S' (vs 0% of correct rows). On those rows the target value equals the source mapping for discount_amount (discount_cents / 100.0), not 'tax_cents / 100.0'.
- **Root cause:** Mapping error in the pipeline: tax_amount is populated from discount_cents (the source of discount_amount) instead of tax_cents when region_code = 'S'.
- **Action:** Fix the pipeline to load tax_amount as 'tax_cents / 100.0' as the mapping document specifies, then reprocess every affected business date and re-run this validation.
- **Owner:** Data engineering

### fact_payment · 2026-11-15

- **Finding:** 304 business keys appear more than once in fact_payment for 2026-11-15. The partition was written by payment_fact_load-20261115-01 (304 rows), payment_fact_load-20261115-02 (304 rows).
- **Root cause:** The batch was loaded twice: a retry appended rows instead of replacing the partition, so the load is not idempotent.
- **Action:** Delete batch payment_fact_load-20261115-02. Make the load idempotent: MERGE on payment_id, or delete and re-insert the business_date partition in one transaction.
- **Owner:** Data engineering

