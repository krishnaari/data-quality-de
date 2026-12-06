-- Reconciliation checks generated from the source-to-target mapping document.
-- :start_date and :end_date bound the business dates being validated.

-- dim_customer.ROW_COUNT  [error]  Row count matches the filtered source
-- source
SELECT 'ALL' AS partition_value, COUNT(*) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, COUNT(*) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.KEY_DISTINCT.customer_id  [error]  Every source business key is present in the target
-- source
SELECT 'ALL' AS partition_value, COUNT(DISTINCT s.customer_id) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, COUNT(DISTINCT t.customer_id) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.DUPLICATE_KEYS.customer_id  [error]  No business key appears more than once in the target
-- target
SELECT 'ALL' AS partition_value, COUNT(*) - COUNT(DISTINCT t.customer_id) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.COUNT_DISTINCT.full_name  [error]  Distinct values of full_name match the source after 'CONCAT(TRIM(first_name), ' ', TRIM(last_name))'
-- source
SELECT 'ALL' AS partition_value, COUNT(DISTINCT (TRIM(s.first_name) || ' ' || TRIM(s.last_name))) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, COUNT(DISTINCT t.full_name) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.NULL_COUNT.full_name  [error]  full_name has the same number of NULLs as the transformed source
-- source
SELECT 'ALL' AS partition_value, SUM(CASE WHEN (TRIM(s.first_name) || ' ' || TRIM(s.last_name)) IS NULL THEN 1 ELSE 0 END) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, SUM(CASE WHEN t.full_name IS NULL THEN 1 ELSE 0 END) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.COUNT_DISTINCT.email  [error]  Distinct values of email match the source after 'LOWER(TRIM(email))'
-- source
SELECT 'ALL' AS partition_value, COUNT(DISTINCT LOWER(TRIM(s.email))) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, COUNT(DISTINCT t.email) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.NULL_COUNT.email  [warn]  email has the same number of NULLs as the transformed source
-- source
SELECT 'ALL' AS partition_value, SUM(CASE WHEN LOWER(TRIM(s.email)) IS NULL THEN 1 ELSE 0 END) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, SUM(CASE WHEN t.email IS NULL THEN 1 ELSE 0 END) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.COUNT_DISTINCT.segment_name  [error]  Distinct values of segment_name match the source after 'LOOKUP(ref_segment, segment_code -> segment_name)'
-- source
SELECT 'ALL' AS partition_value, COUNT(DISTINCT (SELECT l.segment_name FROM ref_segment l WHERE l.segment_code = s.segment_code)) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, COUNT(DISTINCT t.segment_name) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.NULL_COUNT.segment_name  [warn]  segment_name has the same number of NULLs as the transformed source
-- source
SELECT 'ALL' AS partition_value, SUM(CASE WHEN (SELECT l.segment_name FROM ref_segment l WHERE l.segment_code = s.segment_code) IS NULL THEN 1 ELSE 0 END) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, SUM(CASE WHEN t.segment_name IS NULL THEN 1 ELSE 0 END) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.COUNT_DISTINCT.region  [error]  Distinct values of region match the source after 'MAP(region_code: E=East, W=West, N=North, S=South)'
-- source
SELECT 'ALL' AS partition_value, COUNT(DISTINCT CASE s.region_code WHEN 'E' THEN 'East' WHEN 'W' THEN 'West' WHEN 'N' THEN 'North' WHEN 'S' THEN 'South' END) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, COUNT(DISTINCT t.region) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.NULL_COUNT.region  [error]  region has the same number of NULLs as the transformed source
-- source
SELECT 'ALL' AS partition_value, SUM(CASE WHEN CASE s.region_code WHEN 'E' THEN 'East' WHEN 'W' THEN 'West' WHEN 'N' THEN 'North' WHEN 'S' THEN 'South' END IS NULL THEN 1 ELSE 0 END) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, SUM(CASE WHEN t.region IS NULL THEN 1 ELSE 0 END) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.SUM.is_active  [error]  Total of is_active matches the source after 'CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END'
-- source
SELECT 'ALL' AS partition_value, ROUND(SUM(CASE WHEN s.status = 'ACTIVE' THEN 1 ELSE 0 END), 2) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, ROUND(SUM(t.is_active), 2) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- dim_customer.NULL_COUNT.is_active  [error]  is_active has the same number of NULLs as the transformed source
-- source
SELECT 'ALL' AS partition_value, SUM(CASE WHEN CASE WHEN s.status = 'ACTIVE' THEN 1 ELSE 0 END IS NULL THEN 1 ELSE 0 END) AS value
FROM crm_customer s
WHERE (status <> 'TEST')
GROUP BY 1;
-- target
SELECT 'ALL' AS partition_value, SUM(CASE WHEN t.is_active IS NULL THEN 1 ELSE 0 END) AS value
FROM dim_customer t
WHERE 1 = 1
GROUP BY 1;

-- fact_invoice.ROW_COUNT  [error]  Row count matches the filtered source
-- source
SELECT s.business_date AS partition_value, COUNT(*) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(*) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.KEY_DISTINCT.invoice_id  [error]  Every source business key is present in the target
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.invoice_id) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.invoice_id) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.DUPLICATE_KEYS.invoice_id  [error]  No business key appears more than once in the target
-- target
SELECT t.business_date AS partition_value, COUNT(*) - COUNT(DISTINCT t.invoice_id) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.COUNT_DISTINCT.customer_id  [error]  Distinct values of customer_id match the source after 'Direct'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.customer_id) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.customer_id) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.customer_id  [error]  customer_id has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.customer_id IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.customer_id IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.COUNT_DISTINCT.invoice_date  [error]  Distinct values of invoice_date match the source after 'Direct'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.invoice_date) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.invoice_date) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.invoice_date  [error]  invoice_date has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.invoice_date IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.invoice_date IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.COUNT_DISTINCT.currency  [error]  Distinct values of currency match the source after 'Direct'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.currency) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.currency) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.currency  [error]  currency has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.currency IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.currency IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.COUNT_DISTINCT.region  [error]  Distinct values of region match the source after 'MAP(region_code: E=East, W=West, N=North, S=South)'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT CASE s.region_code WHEN 'E' THEN 'East' WHEN 'W' THEN 'West' WHEN 'N' THEN 'North' WHEN 'S' THEN 'South' END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.region) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.region  [error]  region has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN CASE s.region_code WHEN 'E' THEN 'East' WHEN 'W' THEN 'West' WHEN 'N' THEN 'North' WHEN 'S' THEN 'South' END IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.region IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.COUNT_DISTINCT.invoice_status  [error]  Distinct values of invoice_status match the source after 'Direct'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.status) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.invoice_status) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.invoice_status  [error]  invoice_status has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.status IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.invoice_status IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.SUM.gross_amount  [error]  Total of gross_amount matches the source after 'gross_amount_cents / 100.0'
-- source
SELECT s.business_date AS partition_value, ROUND(SUM(s.gross_amount_cents / 100.0), 2) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, ROUND(SUM(t.gross_amount), 2) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.gross_amount  [error]  gross_amount has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.gross_amount_cents / 100.0 IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.gross_amount IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.SUM.discount_amount  [error]  Total of discount_amount matches the source after 'discount_cents / 100.0'
-- source
SELECT s.business_date AS partition_value, ROUND(SUM(s.discount_cents / 100.0), 2) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, ROUND(SUM(t.discount_amount), 2) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.discount_amount  [error]  discount_amount has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.discount_cents / 100.0 IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.discount_amount IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.SUM.tax_amount  [error]  Total of tax_amount matches the source after 'tax_cents / 100.0'
-- source
SELECT s.business_date AS partition_value, ROUND(SUM(s.tax_cents / 100.0), 2) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, ROUND(SUM(t.tax_amount), 2) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.tax_amount  [error]  tax_amount has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.tax_cents / 100.0 IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.tax_amount IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.SUM.net_amount  [error]  Total of net_amount matches the source after '(gross_amount_cents - discount_cents + tax_cents) / 100.0'
-- source
SELECT s.business_date AS partition_value, ROUND(SUM((s.gross_amount_cents - s.discount_cents + s.tax_cents) / 100.0), 2) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, ROUND(SUM(t.net_amount), 2) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_invoice.NULL_COUNT.net_amount  [error]  net_amount has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN (s.gross_amount_cents - s.discount_cents + s.tax_cents) / 100.0 IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_invoice s
WHERE (status <> 'TEST') AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.net_amount IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_invoice t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.ROW_COUNT  [error]  Row count matches the filtered source
-- source
SELECT s.business_date AS partition_value, COUNT(*) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(*) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.KEY_DISTINCT.payment_id  [error]  Every source business key is present in the target
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.payment_id) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.payment_id) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.DUPLICATE_KEYS.payment_id  [error]  No business key appears more than once in the target
-- target
SELECT t.business_date AS partition_value, COUNT(*) - COUNT(DISTINCT t.payment_id) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.COUNT_DISTINCT.invoice_id  [error]  Distinct values of invoice_id match the source after 'Direct'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.invoice_id) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.invoice_id) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.NULL_COUNT.invoice_id  [error]  invoice_id has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.invoice_id IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.invoice_id IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.COUNT_DISTINCT.customer_id  [error]  Distinct values of customer_id match the source after 'Direct'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT s.customer_id) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.customer_id) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.NULL_COUNT.customer_id  [error]  customer_id has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.customer_id IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.customer_id IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.COUNT_DISTINCT.payment_date  [error]  Distinct values of payment_date match the source after 'DATE(paid_at)'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT DATE(s.paid_at)) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.payment_date) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.NULL_COUNT.payment_date  [error]  payment_date has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN DATE(s.paid_at) IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.payment_date IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.SUM.amount  [error]  Total of amount matches the source after 'amount_cents / 100.0'
-- source
SELECT s.business_date AS partition_value, ROUND(SUM(s.amount_cents / 100.0), 2) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, ROUND(SUM(t.amount), 2) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.NULL_COUNT.amount  [error]  amount has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN s.amount_cents / 100.0 IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.amount IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.COUNT_DISTINCT.payment_method  [error]  Distinct values of payment_method match the source after 'MAP(method_code: CARD=Card, ACH=Bank transfer, CASH=Cash, WALL=Digital wallet)'
-- source
SELECT s.business_date AS partition_value, COUNT(DISTINCT CASE s.method_code WHEN 'CARD' THEN 'Card' WHEN 'ACH' THEN 'Bank transfer' WHEN 'CASH' THEN 'Cash' WHEN 'WALL' THEN 'Digital wallet' END) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, COUNT(DISTINCT t.payment_method) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;

-- fact_payment.NULL_COUNT.payment_method  [error]  payment_method has the same number of NULLs as the transformed source
-- source
SELECT s.business_date AS partition_value, SUM(CASE WHEN CASE s.method_code WHEN 'CARD' THEN 'Card' WHEN 'ACH' THEN 'Bank transfer' WHEN 'CASH' THEN 'Cash' WHEN 'WALL' THEN 'Digital wallet' END IS NULL THEN 1 ELSE 0 END) AS value
FROM billing_payment s
WHERE 1 = 1 AND s.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
-- target
SELECT t.business_date AS partition_value, SUM(CASE WHEN t.payment_method IS NULL THEN 1 ELSE 0 END) AS value
FROM fact_payment t
WHERE 1 = 1 AND t.business_date BETWEEN :start_date AND :end_date
GROUP BY 1;
