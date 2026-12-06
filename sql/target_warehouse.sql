-- Target: analytics tables in the cloud database, loaded by three pipelines.
CREATE TABLE dim_customer (
    customer_key   INTEGER      PRIMARY KEY,        -- surrogate key
    customer_id    INTEGER      NOT NULL,
    full_name      VARCHAR(90)  NOT NULL,
    email          VARCHAR(120),
    segment_name   VARCHAR(40),
    region         VARCHAR(10)  NOT NULL,
    is_active      SMALLINT     NOT NULL,
    batch_id       VARCHAR(40)  NOT NULL,
    loaded_at      TIMESTAMP    NOT NULL
);

CREATE TABLE fact_invoice (
    invoice_id       INTEGER        NOT NULL,
    customer_id      INTEGER        NOT NULL,
    invoice_date     DATE           NOT NULL,
    business_date    DATE           NOT NULL,
    currency         CHAR(3)        NOT NULL,
    region           VARCHAR(10)    NOT NULL,
    invoice_status   VARCHAR(8)     NOT NULL,
    gross_amount     DECIMAL(12,2)  NOT NULL,
    discount_amount  DECIMAL(12,2)  NOT NULL,
    tax_amount       DECIMAL(12,2)  NOT NULL,
    net_amount       DECIMAL(12,2)  NOT NULL,
    batch_id         VARCHAR(40)    NOT NULL,
    loaded_at        TIMESTAMP      NOT NULL
);
CREATE INDEX ix_fact_invoice_bd ON fact_invoice (business_date);

CREATE TABLE fact_payment (
    payment_id      INTEGER        NOT NULL,
    invoice_id      INTEGER        NOT NULL,
    customer_id     INTEGER        NOT NULL,
    payment_date    DATE           NOT NULL,
    business_date   DATE           NOT NULL,
    amount          DECIMAL(12,2)  NOT NULL,
    payment_method  VARCHAR(20)    NOT NULL,
    batch_id        VARCHAR(40)    NOT NULL,
    loaded_at       TIMESTAMP      NOT NULL
);
CREATE INDEX ix_fact_payment_bd ON fact_payment (business_date);

-- Pipeline run log written by the loads (used to explain duplicate batches)
CREATE TABLE etl_batch_log (
    batch_id       VARCHAR(40)  PRIMARY KEY,
    pipeline       VARCHAR(40)  NOT NULL,
    business_date  DATE,
    rows_loaded    INTEGER      NOT NULL,
    started_at     TIMESTAMP    NOT NULL,
    status         VARCHAR(10)  NOT NULL
);
