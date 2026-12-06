"""Write the sample source-to-target workbook in mappings/ (run once; the .xlsx is committed).

The layout follows a typical STT workbook: a document sheet, a table mapping sheet and a
column mapping sheet, each with a title block above the header row.
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

OUT = Path(__file__).resolve().parents[1] / "mappings" / "billing_stt.xlsx"
HEAD = PatternFill("solid", fgColor="1F4E79")

DOC = [("Document", "Billing and CRM to cloud database: source-to-target mapping"),
       ("Version", "1.3"), ("Owner", "Data Engineering"), ("Source system", "Billing and CRM (operational database)"),
       ("Target", "Cloud database, analytics schema"), ("Pipelines", "customer_dim_load, invoice_fact_load"),
       ("Note", "Amounts are stored in cents in the source and in currency units in the target.")]

TABLES = [
    ["Pipeline", "Target Table", "Source Table", "Source Filter", "Load Type", "Business Key (Source)",
     "Business Key (Target)", "Partition Column (Source)", "Partition Column (Target)"],
    ["customer_dim_load", "dim_customer", "crm_customer", "status <> 'TEST'", "full_refresh", "customer_id", "customer_id", "", ""],
    ["invoice_fact_load", "fact_invoice", "billing_invoice", "status <> 'TEST'", "incremental", "invoice_id", "invoice_id",
     "business_date", "business_date"],
]

COLUMNS = [
    ["Target Table", "Target Column", "Target Data Type", "Nullable", "Source Table", "Source Column(s)",
     "Transformation Rule", "Check Role", "Notes"],
    ["dim_customer", "customer_key", "INTEGER", "N", "", "", "System generated", "", "Surrogate key"],
    ["dim_customer", "customer_id", "INTEGER", "N", "crm_customer", "customer_id", "Direct", "Key", ""],
    ["dim_customer", "full_name", "VARCHAR(90)", "N", "crm_customer", "first_name, last_name",
     "CONCAT(TRIM(first_name), ' ', TRIM(last_name))", "Attribute", ""],
    ["dim_customer", "email", "VARCHAR(120)", "Y", "crm_customer", "email", "LOWER(TRIM(email))", "Attribute",
     "Standardize case and spaces"],
    ["dim_customer", "segment_name", "VARCHAR(40)", "Y", "crm_customer", "segment_code",
     "LOOKUP(ref_segment, segment_code -> segment_name)", "Attribute", "Reference data lookup"],
    ["dim_customer", "region", "VARCHAR(10)", "N", "crm_customer", "region_code",
     "MAP(region_code: E=East, W=West, N=North, S=South)", "Attribute", ""],
    ["dim_customer", "is_active", "SMALLINT", "N", "crm_customer", "status",
     "CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END", "Metric", "Sum = active customers"],
    ["dim_customer", "batch_id", "VARCHAR(40)", "N", "", "", "System generated", "", "Audit"],
    ["dim_customer", "loaded_at", "TIMESTAMP", "N", "", "", "System generated", "", "Audit"],
    ["fact_invoice", "invoice_id", "INTEGER", "N", "billing_invoice", "invoice_id", "Direct", "", ""],
    ["fact_invoice", "customer_id", "INTEGER", "N", "billing_invoice", "customer_id", "Direct", "Attribute", ""],
    ["fact_invoice", "invoice_date", "DATE", "N", "billing_invoice", "invoice_date", "Direct", "", ""],
    ["fact_invoice", "business_date", "DATE", "N", "billing_invoice", "business_date", "Direct", "", "Load partition"],
    ["fact_invoice", "currency", "CHAR(3)", "N", "billing_invoice", "currency", "Direct", "", ""],
    ["fact_invoice", "region", "VARCHAR(10)", "N", "billing_invoice", "region_code",
     "MAP(region_code: E=East, W=West, N=North, S=South)", "", ""],
    ["fact_invoice", "invoice_status", "VARCHAR(8)", "N", "billing_invoice", "status", "Direct", "", ""],
    ["fact_invoice", "gross_amount", "DECIMAL(12,2)", "N", "billing_invoice", "gross_amount_cents", "gross_amount_cents / 100.0", "", "Cents to dollars"],
    ["fact_invoice", "discount_amount", "DECIMAL(12,2)", "N", "billing_invoice", "discount_cents", "discount_cents / 100.0", "", ""],
    ["fact_invoice", "tax_amount", "DECIMAL(12,2)", "N", "billing_invoice", "tax_cents", "tax_cents / 100.0", "", ""],
    ["fact_invoice", "net_amount", "DECIMAL(12,2)", "N", "billing_invoice", "gross_amount_cents, discount_cents, tax_cents",
     "(gross_amount_cents - discount_cents + tax_cents) / 100.0", "Metric", "Gross less discount plus tax"],
    ["fact_invoice", "batch_id", "VARCHAR(40)", "N", "", "", "System generated", "", "Audit"],
    ["fact_invoice", "loaded_at", "TIMESTAMP", "N", "", "", "System generated", "", "Audit"],
]


def sheet(wb, title, heading, rows):
    ws = wb.create_sheet(title)
    ws.append([heading])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    for i, r in enumerate(rows):
        ws.append(r)
        if i == 0:
            for c in ws[ws.max_row]:
                c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(48, max(12, *(len(str(c.value or "")) + 2 for c in col[2:])))
    for row in ws.iter_rows(min_row=4):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "Document"
    for k, v in DOC:
        ws.append([k, v])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 16, 80
    sheet(wb, "Table Mapping", "Table mapping", TABLES)
    sheet(wb, "Column Mapping", "Column mapping", COLUMNS)
    OUT.parent.mkdir(exist_ok=True)
    wb.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
