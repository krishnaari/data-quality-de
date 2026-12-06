# Data Quality Agent for Data Pipelines

**An AWS Bedrock agent that reads source-to-target mapping documentation, builds a validation model in the
cloud database, and proves whether each pipeline load is complete and correct.**

Data engineering teams already write the contract for every pipeline: the source-to-target (STT) mapping
document. This agent turns that document into reconciliation checks, without anyone hand-writing them. It then
compares each load with its source, by business date, on four things:

| Comparison | What it proves |
|---|---|
| **Row counts** | Every source row that passes the documented filter reached the target |
| **Key completeness and duplicates** | Every business key arrived exactly once |
| **Sums of key metrics** | Amounts survived the documented transformation, for example `SUM(gross_amount_cents / 100.0)` vs `SUM(gross_amount)` |
| **Distinct counts of attributes** | Lookups and code mappings kept every value, and no value turned into NULL |

Each table and business date gets a **completeness status**. Anything that is not complete is drilled into at row
level, and the agent reports the root cause, the corrective action and an owner.

> All data is synthetic. `dqde init` generates a billing source system and runs three pipelines with four
> realistic production bugs planted, so every finding can be checked against a known answer.

---

## Contents

- [Architecture](#architecture)
- [How it works](#how-it-works)
  - [1. Read the mapping document](#1-read-the-mapping-document)
  - [2. Build the validation model](#2-build-the-validation-model)
  - [3. Reconcile by business date](#3-reconcile-by-business-date)
  - [4. Decide completeness](#4-decide-completeness)
  - [5. Find the root cause](#5-find-the-root-cause)
- [The agent](#the-agent)
- [Pipeline gate in Airflow](#pipeline-gate-in-airflow)
- [Validation model schema](#validation-model-schema)
- [Example output](#example-output)
- [Evaluation](#evaluation)
- [Quick start](#quick-start)
- [Project structure](#project-structure)
- [Production notes](#production-notes)

---

## Architecture

```mermaid
flowchart TB
  subgraph DOCS["Mapping documentation · the contract"]
    direction LR
    M1["STT workbook (.xlsx)<br/>Table Mapping + Column Mapping sheets"]
    M2["Mapping spec (.md)<br/>tables written by analysts"]
    M3["CSV export<br/>tables + columns"]
    M1 ~~~ M2 ~~~ M3
  end

  subgraph DATA["Data flow being validated"]
    direction LR
    subgraph SRC["Source system"]
      direction TB
      S1[("crm_customer · ref_segment")]
      S2[("billing_invoice")]
      S3[("billing_payment")]
      S1 ~~~ S2 ~~~ S3
    end
    subgraph PIPE["ETL pipelines"]
      direction TB
      P1["customer_dim_load<br/>full refresh"]
      P2["invoice_fact_load<br/>incremental by business date"]
      P3["payment_fact_load<br/>incremental by business date"]
      P1 ~~~ P2 ~~~ P3
    end
    subgraph TGT["Cloud database · target"]
      direction TB
      T1[("dim_customer")]
      T2[("fact_invoice")]
      T3[("fact_payment")]
      T1 ~~~ T2 ~~~ T3
    end
    SRC --> PIPE --> TGT
  end

  subgraph AGENT["Data Quality Agent · AWS Bedrock + LangChain"]
    direction TB
    FM["Bedrock foundation model · Converse API<br/>plans the tool calls and writes the explanation"]
    subgraph STEPS["Tools"]
      direction LR
      A1["1 · read_mapping_document<br/>parse · compile rules to SQL<br/>check against both catalogs"]
      A2["2 · build_validation_model<br/>generate checks<br/>SQL for each side"]
      A3["3 · run_reconciliation<br/>aggregate each side<br/>per business date · compare"]
      A4["4 · get_completeness_status<br/>COMPLETE · INCOMPLETE<br/>DUPLICATED · INACCURATE"]
      A5["5 · explain_failure<br/>row-level drill-down<br/>root cause · action · owner"]
      A1 --> A2 --> A3 --> A4 --> A5
    end
    FM <-.-> STEPS
  end

  subgraph VM["Validation model · in the cloud database"]
    direction LR
    V1[("dq_mapping_document<br/>dq_mapping_table<br/>dq_mapping_column")]
    V2[("dq_validation_check<br/>source_sql · target_sql<br/>tolerance · severity")]
    V3[("dq_validation_run<br/>dq_validation_result<br/>dq_pipeline_completeness")]
    V4[("dq_key_exception<br/>dq_diagnosis")]
    V1 ~~~ V2 ~~~ V3 ~~~ V4
  end

  subgraph OUT["Outputs"]
    direction LR
    O1["Pipeline gate<br/>Airflow task fails unless COMPLETE"]
    O2["Reconciliation report<br/>Markdown + JSON"]
    O3["Generated SQL<br/>validation_checks.sql"]
    O1 ~~~ O2 ~~~ O3
  end

  DOCS --> AGENT
  DATA -- "aggregates only, run where the data lives" --> AGENT
  AGENT --> VM
  VM --> OUT
```

| Component | Role |
|---|---|
| **Mapping documentation** | The contract. It can be an STT workbook, a Markdown spec or CSV files. It defines the source table, filter, business key, load partition and, for each target column, the source columns and transformation rule |
| **Data Quality Agent** | A LangChain `create_agent` on a Bedrock foundation model (Converse API). The model plans the tool calls and writes the explanation. The checks themselves are deterministic SQL |
| **Validation model** | Tables in the cloud database that hold the parsed mapping, the generated checks with the SQL for each side, and every run's results, completeness, key exceptions and diagnoses |
| **Source and target** | Separate systems. Each side runs its own aggregate queries where the data lives, and only small result sets are compared. No data is copied across, and no cross-database join is needed |
| **Outputs** | A pipeline gate (the Airflow task fails unless the load is complete), a reconciliation report, and the generated SQL for review |

---

## How it works

```mermaid
sequenceDiagram
  autonumber
  participant AF as Airflow
  participant AG as Data Quality Agent
  participant DOC as Mapping document
  participant SRC as Source system
  participant TGT as Cloud database
  AF->>TGT: load_invoice_fact_load (business date D)
  AF->>AG: dq_gate: validate invoice_fact_load for D
  AG->>DOC: read table and column mappings
  AG->>SRC: check source columns, filters and rules compile
  AG->>TGT: check target columns exist, store validation model
  par source side
    AG->>SRC: COUNT, SUM(rule), COUNT DISTINCT(rule), NULLs<br/>WHERE filter AND business_date = D
  and target side
    AG->>TGT: COUNT, SUM, COUNT DISTINCT, NULLs, duplicate keys<br/>WHERE business_date = D
  end
  AG->>AG: compare with tolerance, classify completeness
  alt not COMPLETE
    AG->>SRC: keys and rows for D only
    AG->>TGT: keys and values for D only
    AG->>AG: key diff · profile missing rows · column swap test
    AG->>TGT: write dq_key_exception and dq_diagnosis
    AG-->>AF: exit 1, publish is blocked
  else COMPLETE
    AG-->>AF: exit 0, publish runs
  end
```

### 1. Read the mapping document

The agent accepts the formats teams actually use. It reads every file in a folder and merges them:

| Format | Layout |
|---|---|
| `.xlsx` | An STT workbook with a **Table Mapping** sheet and a **Column Mapping** sheet. Header rows may sit under a title block |
| `.md` | A written spec with a table-mapping table and a column-mapping table, as in [`mappings/payments_mapping.md`](mappings/payments_mapping.md) |
| `.csv` | A table-mapping file and a column-mapping file |

**Table mapping:** pipeline, target table, source table, source filter, load type, business key on each side, and
partition (business date) column on each side.

**Column mapping:** target column, data type, nullable, source column(s), transformation rule, and check role.

Transformation rules are compiled to SQL on the source side, so the documented rule is the one tested:

| Rule as written in the document | Compiled source expression |
|---|---|
| `Direct` | `s.customer_id` |
| `gross_amount_cents / 100.0` | `s.gross_amount_cents / 100.0` |
| `CONCAT(TRIM(first_name), ' ', TRIM(last_name))` | `(TRIM(s.first_name) \|\| ' ' \|\| TRIM(s.last_name))` |
| `LOOKUP(ref_segment, segment_code -> segment_name)` | `(SELECT l.segment_name FROM ref_segment l WHERE l.segment_code = s.segment_code)` |
| `MAP(region_code: E=East, W=West, N=North, S=South)` | `CASE s.region_code WHEN 'E' THEN 'East' ... END` |
| `System generated` | not compared (surrogate keys, audit columns) |

**Check roles** come from the document. Where the document leaves the role blank, the agent infers it: the business
key from the table mapping, metrics from numeric types, dates from date types, and attributes otherwise.

**The document is validated before anything is built.** Every source and target column must exist, every rule and
filter must compile on the source, and both keys must be present. Target columns the document does not map are
reported as warnings. A document with errors is rejected with a list of the problems, so bad documentation never
turns into silent false passes.

### 2. Build the validation model

For each target table the agent generates checks and stores them in `dq_validation_check`, each with the SQL
for each side:

| Check | Source side | Target side | Severity |
|---|---|---|---|
| `ROW_COUNT` | `COUNT(*)` after the documented filter | `COUNT(*)` | error |
| `KEY_DISTINCT` | `COUNT(DISTINCT business key)` | `COUNT(DISTINCT business key)` | error |
| `DUPLICATE_KEYS` | none | `COUNT(*) - COUNT(DISTINCT key)` must be 0 | error |
| `SUM` (each metric) | `SUM(compiled rule)` | `SUM(column)` | error, tolerance 0.01 |
| `COUNT_DISTINCT` (each attribute and date) | `COUNT(DISTINCT compiled rule)` | `COUNT(DISTINCT column)` | error |
| `NULL_COUNT` (each mapped column) | NULLs after the rule | NULLs | error if not nullable, else warn |

Every query is grouped by the load partition (business date), so a failure points at the batch that caused it.
Snapshot tables are compared as a whole. The sample mapping produces 47 checks. The generated SQL is written to
`reports/validation_checks.sql` for review; see a [sample](docs/sample_validation_checks.sql):

```sql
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
```

The document's content hash is its version. A new version updates checks in place and deactivates checks the
document no longer implies, so the model always matches the current contract.

### 3. Reconcile by business date

For the requested business dates, each check runs on the source and on the target. The engine lines the results
up by partition and records the source value, target value, difference, percentage difference and pass, warn or
fail status in `dq_validation_result`. A week of three pipelines is 251 comparisons and takes well under a second
locally.

### 4. Decide completeness

```mermaid
flowchart TB
  R["Check results for one table and business date"]
  Q1{"All checks pass?"}
  C1["COMPLETE<br/>or COMPLETE_WITH_WARNINGS"]
  Q2{"Target rows or keys<br/>below source?"}
  C2["INCOMPLETE"]
  Q3{"Duplicate keys<br/>in target?"}
  C3["DUPLICATED"]
  Q4{"Target rows above source?"}
  C4["EXTRA_ROWS"]
  C5["INACCURATE<br/>counts match, values do not"]
  D2["Key diff → missing keys<br/>profile missing vs loaded rows<br/>e.g. all created after the latest loaded row = extract cutoff"]
  D3["Duplicate keys + batch_id per partition<br/>two batches = retry appended, load not idempotent"]
  D4["Extra keys vs filtered source<br/>filter drift or source deletes"]
  D5["Compare the column on matched keys<br/>metric: shared slice + column swap test<br/>attribute: source value → target value (lookup gap)"]
  R --> Q1
  Q1 -- yes --> C1
  Q1 -- no --> Q2
  Q2 -- yes --> C2 --> D2
  Q2 -- no --> Q3
  Q3 -- yes --> C3 --> D3
  Q3 -- no --> Q4
  Q4 -- yes --> C4 --> D4
  Q4 -- no --> C5 --> D5
```

| Status | Meaning |
|---|---|
| `COMPLETE` | Every comparison matches |
| `COMPLETE_WITH_WARNINGS` | Only warn-level checks differ (for example, NULLs in a nullable column) |
| `INCOMPLETE` | Rows or business keys are missing from the target |
| `DUPLICATED` | A business key appears more than once in the target |
| `EXTRA_ROWS` | The target has rows the filtered source does not |
| `INACCURATE` | Counts match but values do not (sums, distinct counts or NULLs) |

Status is stored per table and business date in `dq_pipeline_completeness`. The view `v_latest_completeness`
always shows the latest run.

### 5. Find the root cause

Aggregates show that a load is wrong. To show why, the agent goes to row level, but only inside the failed
partition:

| Status | Drill-down | Example finding |
|---|---|---|
| `INCOMPLETE` | Key diff, then compares the missing rows with the loaded ones. If every missing row was created after the latest loaded row, that is an extract cutoff | 13 invoices missing on 2026-11-14, all created after 22:59: late-arriving rows |
| `DUPLICATED` | Lists the duplicate keys and the load batches that wrote the partition | Two batches wrote 2026-11-15: a retry appended instead of replacing |
| `INACCURATE`, metric | Compares the column on matched keys, finds the slice the bad rows share, and tests whether the target value equals a different source column | `tax_amount` was loaded from `discount_cents` for region S |
| `INACCURATE`, attribute | Compares the column on matched keys and groups by source value → target value | Code `SMB-PLUS` became NULL: the lookup has no entry for it |

Each diagnosis gets a recommended action and an owner and is stored in `dq_diagnosis`. The keys behind it go
in `dq_key_exception`, so an engineer can reload exactly what is missing.

---

## The agent

| Tool | Purpose |
|---|---|
| `read_mapping_document` | Parse and validate the document; return pipelines, tables, roles and issues |
| `build_validation_model` | Generate and store the checks |
| `run_reconciliation` | Run the checks for a business date range and pipelines; diagnose failures |
| `get_completeness_status` | Completeness per table and business date from the latest run |
| `explain_failure` | Root cause, evidence, action and owner for a failed table and date |
| `list_key_exceptions` | Missing, extra or duplicate keys behind a failure |

**Two modes.** With `DQDE_LLM_BACKEND=bedrock`, a Bedrock foundation model decides which tools to call and writes
the answer. You can ask it things like *"Was yesterday's invoice load complete?"* or *"Why is fact_payment wrong on
the 15th?"*. The default `offline` mode runs a fixed plan over the same tools, so CI needs no AWS account. In both
modes the numbers come from SQL; the model only orchestrates and explains.

```bash
dqde agent "Validate all pipelines and explain any failures"
```

```text
Read billing_stt.xlsx, payments_mapping.md: 3 target tables in 3 pipelines.
Validation model: 47 checks (3 ROW_COUNT, 3 KEY_DISTINCT, 3 DUPLICATE_KEYS, 13 COUNT_DISTINCT, 19 NULL_COUNT, 6 SUM).
Reconciliation FAILED: 251 comparisons, 15 failed, 1 warnings.
- customer_dim_load → dim_customer: INACCURATE (full table (INACCURATE))
  Root cause (ALL): The pipeline's lookup for segment_name has no entry for SMB-PLUS, so those rows load as NULL.
  Action (Data engineering, with the reference data steward): Refresh the pipeline's lookup from the reference table, ...
- invoice_fact_load → fact_invoice: INCOMPLETE (2026-11-12 (INACCURATE), ..., 2026-11-14 (INCOMPLETE), ...)
  Root cause (2026-11-12, ..., 2026-11-16): Mapping error in the pipeline: tax_amount is populated from discount_cents
  (the source of discount_amount) instead of tax_cents when region_code = 'S'.
  Root cause (2026-11-14): Late-arriving rows: the extract ran before the source finished writing the business date, ...
- payment_fact_load → fact_payment: DUPLICATED (2026-11-15 (DUPLICATED))
  Root cause (2026-11-15): The batch was loaded twice: a retry appended rows instead of replacing the partition, ...
  Action (Data engineering): Delete batch payment_fact_load-20261115-02. Make the load idempotent: MERGE on payment_id, ...
```

---

## Pipeline gate in Airflow

[`dags/data_quality_gate.py`](dags/data_quality_gate.py) puts a reconciliation gate after every load:

```text
load_<pipeline>  →  dq_gate_<pipeline>  →  publish
```

The gate runs `dqde validate --pipeline <name> --start {{ ds }} --end {{ ds }} --fail-on-incomplete`. If the
load is not complete, the task fails and `publish` never runs. The diagnosis is already in the database for the
on-call engineer. A weekly DAG rebuilds the validation model from the mapping folder, so checks follow document
changes.

---

## Validation model schema

```mermaid
erDiagram
  dq_mapping_document ||--o{ dq_mapping_table : "describes"
  dq_mapping_table ||--o{ dq_mapping_column : "maps"
  dq_mapping_document ||--o{ dq_validation_check : "generates"
  dq_validation_run ||--o{ dq_validation_result : "produces"
  dq_validation_check ||--o{ dq_validation_result : "evaluated as"
  dq_validation_run ||--o{ dq_pipeline_completeness : "decides"
  dq_validation_run ||--o{ dq_key_exception : "lists"
  dq_validation_run ||--o{ dq_diagnosis : "explains"
  dq_mapping_document { string document_id PK "content hash = version" string path int table_count string issues }
  dq_mapping_table { string target_table PK string source_table string source_filter string source_partition string source_key string load_type }
  dq_mapping_column { string target_column PK string transformation "as written" string source_expression "compiled SQL" string role "key metric attribute date" }
  dq_validation_check { string check_id PK string check_type string source_sql string target_sql decimal tolerance_abs string severity }
  dq_validation_run { string run_id PK date start_date date end_date int failed string status }
  dq_validation_result { string check_id PK string partition_value PK decimal source_value decimal target_value decimal difference string status }
  dq_pipeline_completeness { string target_table PK string partition_value PK string completeness_status int source_rows int target_rows }
  dq_key_exception { string key_value string exception_type "missing extra duplicate" }
  dq_diagnosis { string finding string root_cause string recommended_action string owner }
```

DDL: [`sql/validation_model.sql`](sql/validation_model.sql). It uses portable types and lives in the cloud database
next to the tables it validates, so results can be queried, joined to pipeline metadata and shown on dashboards.

---

## Example output

From [`docs/sample_reconciliation_report.md`](docs/sample_reconciliation_report.md):

| Target table | 11-10 | 11-11 | 11-12 | 11-13 | 11-14 | 11-15 | 11-16 |
|---|---|---|---|---|---|---|---|
| fact_invoice | ✅ 416/416 | ✅ 399/399 | ❌ 398/398 | ❌ 427/427 | ❌ 389/402 | ❌ 437/437 | ❌ 434/434 |
| fact_payment | ✅ 306/306 | ✅ 267/267 | ✅ 294/294 | ✅ 301/301 | ✅ 283/283 | ❌ 608/304 | ✅ 303/303 |

Cells are target rows / source rows. A matching count does not mean a complete load: 11-12, 11-13, 11-15 and 11-16
have every row but the wrong tax amounts, which only the sum check catches.

| Check | Business date | Source | Target | Difference |
|---|---|---|---|---|
| `fact_invoice.ROW_COUNT` | 2026-11-14 | 402 | 389 | -13 (-3.23%) |
| `fact_invoice.SUM.tax_amount` | 2026-11-12 | 3,269.06 | 2,820.57 | -448.49 (-13.72%) |
| `dim_customer.COUNT_DISTINCT.segment_name` | ALL | 4 | 3 | -1 (-25.00%) |
| `fact_payment.SUM.amount` | 2026-11-15 | 36,699.82 | 73,399.64 | +36,699.82 (+100.00%) |

---

## Evaluation

`python -m dqde.evals.run` checks the agent against [`evals/cases.yaml`](evals/cases.yaml). The gate is 100%,
because a missed defect or a false alarm in a pipeline gate is a production incident.

| Group | Cases |
|---|---|
| **Recall** | Each planted defect gets the right status and the right root cause: late-arriving invoices (INCOMPLETE), tax loaded from discount for one region (INACCURATE on four dates), segment lookup gap (INACCURATE), and a payment batch loaded twice (DUPLICATED) |
| **Precision** | Clean dates are COMPLETE. The documented email standardization and the TEST-record filter are not flagged. A load without defects passes all 251 comparisons |
| **Document** | A broken mapping document (missing key, misspelled filter column, unknown source column, unknown target column) is rejected with each problem named |

```text
PASS  recall    late-arriving-invoices                 2026-11-14:INCOMPLETE
PASS  recall    tax-mapped-from-discount               2026-11-12:INACCURATE; 2026-11-13:INACCURATE; ...
PASS  recall    segment-lookup-null                    ALL:INACCURATE
PASS  recall    payment-batch-loaded-twice             2026-11-15:DUPLICATED
PASS  precision clean-partitions-complete              all complete
PASS  precision email-standardization-not-flagged      1 results
PASS  precision test-records-filtered-not-flagged      1 results
PASS  document  broken-document                        issues found=11, missing=[]
PASS  precision clean-load-passes-everything           PASSED: 0 failed, 0 warnings

Score 100% (gate 100%): PASSED
```

CI runs 17 unit tests, the eval gate and an end-to-end demo on every push, and uploads the report as an artifact.

---

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

dqde init                     # synthetic source system + three pipelines with planted defects
dqde read mappings/           # parse and check the mapping documents
dqde build mappings/          # build the validation model in the database
dqde validate                 # reconcile all business dates; writes reports/reconciliation_report.md
dqde status                   # completeness per table and business date
dqde agent "Validate all pipelines and explain any failures"

dqde init --clean && dqde build && dqde validate   # same pipelines without defects: everything passes
pytest -q && python -m dqde.evals.run
```

**On Amazon Bedrock:**

```bash
export DQDE_LLM_BACKEND=bedrock
export BEDROCK_MODEL_ID=<your Bedrock model id or inference profile id>
export AWS_REGION=us-east-1
dqde agent "Was the invoice load for 2026-11-14 complete? If not, why?"
```

You need `bedrock:InvokeModel` permission on a Bedrock model that supports tool use, and read access to both
databases.

---

## Project structure

```text
data-quality-de/
├── mappings/
│   ├── billing_stt.xlsx            # STT workbook: customer and invoice pipelines
│   └── payments_mapping.md         # Markdown mapping spec: payment pipeline
├── sql/
│   ├── source_system.sql           # synthetic billing and CRM source
│   ├── target_warehouse.sql        # target tables + ETL batch log
│   └── validation_model.sql        # validation model, results, diagnosis, latest-status view
├── src/dqde/
│   ├── mapping.py                  # read .xlsx/.md/.csv, compile rules to SQL, validate the document
│   ├── model.py                    # generate checks and store the validation model
│   ├── engine.py                   # run checks on both sides, compare, classify completeness
│   ├── diagnose.py                 # row-level drill-down, root cause, action, owner
│   ├── agent.py                    # Bedrock + LangChain agent and its tools
│   ├── report.py                   # Markdown and JSON reconciliation report
│   ├── synth.py, pipeline.py       # synthetic source and the three ETL pipelines (with planted defects)
│   ├── evals/run.py                # evaluation harness and gate
│   └── cli.py, config.py, db.py, llm.py
├── dags/data_quality_gate.py       # Airflow: load → DQ gate → publish
├── evals/                          # golden cases and a broken mapping fixture
├── docs/                           # sample report and generated SQL
├── scripts/build_sample_stt.py     # writes the sample STT workbook
├── tests/
└── .github/workflows/ci.yml
```

---

## Production notes

| Concern | Approach |
|---|---|
| Different engines on each side | Each side's SQL runs on its own connection, so the source can be an operational database and the target a cloud database. Only aggregates cross the network |
| Large tables | Checks are grouped by partition and bounded by business date, so they use partition pruning. Row-level drill-down runs only for failed partitions; for very large partitions, compare hashed key buckets first, then keys inside the mismatched buckets |
| Floating point | Sums are rounded to cents on both sides, with an absolute tolerance per check |
| Late data | Re-run the gate for the last N business dates to catch rows that arrive after the load |
| Document changes | The content hash versions the model; checks the new version no longer implies are deactivated, not deleted, so history stays explainable |
| Access | The agent needs read access only. Results and diagnoses are written to the validation model schema |

---

## License

MIT. See [LICENSE](LICENSE).
