-- Validation model: built by the Data Quality Agent from the source-to-target mapping document.
-- Portable SQL; lives in the cloud database next to the tables it validates.

-- 1. The mapping, as read from the document
CREATE TABLE dq_mapping_document (
    document_id    VARCHAR(64)   PRIMARY KEY,           -- content hash: a changed document is a new version
    path           VARCHAR(400)  NOT NULL,
    doc_format     VARCHAR(10)   NOT NULL,               -- xlsx, csv, md
    table_count    INTEGER       NOT NULL,
    column_count   INTEGER       NOT NULL,
    issues         TEXT,                                  -- JSON list of problems found in the document
    parsed_at      TIMESTAMP     NOT NULL
);

CREATE TABLE dq_mapping_table (
    document_id       VARCHAR(64)   NOT NULL REFERENCES dq_mapping_document (document_id),
    pipeline          VARCHAR(60)   NOT NULL,
    target_table      VARCHAR(60)   NOT NULL,
    source_table      VARCHAR(60)   NOT NULL,
    source_filter     VARCHAR(400),
    source_partition  VARCHAR(60),                        -- business date column, NULL for snapshot loads
    target_partition  VARCHAR(60),
    source_key        VARCHAR(60)   NOT NULL,
    target_key        VARCHAR(60)   NOT NULL,
    load_type         VARCHAR(20)   NOT NULL,             -- full_refresh, incremental
    PRIMARY KEY (document_id, target_table)
);

CREATE TABLE dq_mapping_column (
    document_id        VARCHAR(64)   NOT NULL,
    target_table       VARCHAR(60)   NOT NULL,
    target_column      VARCHAR(60)   NOT NULL,
    source_columns     VARCHAR(200),
    transformation     VARCHAR(400),                      -- as written in the document
    source_expression  VARCHAR(800)  NOT NULL,            -- compiled SQL on the source side
    role               VARCHAR(10)   NOT NULL,            -- key, metric, attribute, date, partition, audit
    nullable           SMALLINT      NOT NULL,
    PRIMARY KEY (document_id, target_table, target_column)
);

-- 2. Generated checks: one row per comparison, with the SQL for each side
CREATE TABLE dq_validation_check (
    check_id        VARCHAR(120)  PRIMARY KEY,            -- <target_table>.<CHECK_TYPE>[.<column>]
    document_id     VARCHAR(64)   NOT NULL,
    pipeline        VARCHAR(60)   NOT NULL,
    target_table    VARCHAR(60)   NOT NULL,
    check_type      VARCHAR(20)   NOT NULL,               -- ROW_COUNT, KEY_DISTINCT, DUPLICATE_KEYS, SUM, COUNT_DISTINCT, NULL_COUNT
    column_name     VARCHAR(60),
    source_sql      TEXT,                                  -- NULL for target-only checks
    target_sql      TEXT          NOT NULL,
    tolerance_abs   DECIMAL(12,4) NOT NULL DEFAULT 0,
    severity        VARCHAR(6)    NOT NULL,               -- error, warn
    description     VARCHAR(400)  NOT NULL,
    is_active       SMALLINT      NOT NULL DEFAULT 1
);

-- 3. Runs and results
CREATE TABLE dq_validation_run (
    run_id        VARCHAR(36)   PRIMARY KEY,
    document_id   VARCHAR(64)   NOT NULL,
    start_date    DATE,
    end_date      DATE,
    pipelines     VARCHAR(400)  NOT NULL,
    checks_run    INTEGER       NOT NULL,
    failed        INTEGER       NOT NULL,
    warned        INTEGER       NOT NULL,
    status        VARCHAR(12)   NOT NULL,                 -- PASSED, WARN, FAILED
    started_at    TIMESTAMP     NOT NULL,
    finished_at   TIMESTAMP     NOT NULL
);

CREATE TABLE dq_validation_result (
    run_id           VARCHAR(36)    NOT NULL REFERENCES dq_validation_run (run_id),
    check_id         VARCHAR(120)   NOT NULL REFERENCES dq_validation_check (check_id),
    partition_value  VARCHAR(20)    NOT NULL,             -- business date, or 'ALL' for snapshot tables
    source_value     DECIMAL(20,4),
    target_value     DECIMAL(20,4),
    difference       DECIMAL(20,4),
    difference_pct   DECIMAL(10,4),
    status           VARCHAR(6)     NOT NULL,             -- pass, warn, fail
    PRIMARY KEY (run_id, check_id, partition_value)
);

CREATE TABLE dq_pipeline_completeness (
    run_id               VARCHAR(36)  NOT NULL,
    pipeline             VARCHAR(60)  NOT NULL,
    target_table         VARCHAR(60)  NOT NULL,
    partition_value      VARCHAR(20)  NOT NULL,
    completeness_status  VARCHAR(24)  NOT NULL,           -- COMPLETE, COMPLETE_WITH_WARNINGS, INCOMPLETE, DUPLICATED, EXTRA_ROWS, INACCURATE
    source_rows          INTEGER,
    target_rows          INTEGER,
    failed_checks        TEXT,
    PRIMARY KEY (run_id, target_table, partition_value)
);

CREATE TABLE dq_key_exception (
    run_id           VARCHAR(36)  NOT NULL,
    target_table     VARCHAR(60)  NOT NULL,
    partition_value  VARCHAR(20)  NOT NULL,
    key_value        VARCHAR(60)  NOT NULL,
    exception_type   VARCHAR(24)  NOT NULL                -- missing_in_target, extra_in_target, duplicate_in_target
);

CREATE TABLE dq_diagnosis (
    run_id              VARCHAR(36)   NOT NULL,
    target_table        VARCHAR(60)   NOT NULL,
    partition_value     VARCHAR(20)   NOT NULL,
    check_id            VARCHAR(120)  NOT NULL,
    finding             TEXT          NOT NULL,
    root_cause          VARCHAR(400)  NOT NULL,
    recommended_action  VARCHAR(600)  NOT NULL,
    owner               VARCHAR(60)   NOT NULL
);

-- Latest completeness per table and partition, for dashboards and pipeline gates
CREATE VIEW v_latest_completeness AS
SELECT c.*
FROM dq_pipeline_completeness c
JOIN (SELECT run_id FROM dq_validation_run ORDER BY finished_at DESC LIMIT 1) r ON r.run_id = c.run_id;
