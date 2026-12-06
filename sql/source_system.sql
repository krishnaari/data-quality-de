-- Source system: billing and CRM (operational database). Amounts are stored in cents.
CREATE TABLE ref_segment (
    segment_code   VARCHAR(12)  PRIMARY KEY,
    segment_name   VARCHAR(40)  NOT NULL
);

CREATE TABLE crm_customer (
    customer_id    INTEGER      PRIMARY KEY,
    first_name     VARCHAR(40)  NOT NULL,
    last_name      VARCHAR(40)  NOT NULL,
    email          VARCHAR(120),
    segment_code   VARCHAR(12)  NOT NULL REFERENCES ref_segment (segment_code),
    region_code    CHAR(1)      NOT NULL,           -- E, W, N, S
    status         VARCHAR(10)  NOT NULL,           -- ACTIVE, CLOSED, TEST
    created_at     TIMESTAMP    NOT NULL
);

CREATE TABLE billing_invoice (
    invoice_id          INTEGER     PRIMARY KEY,
    customer_id         INTEGER     NOT NULL REFERENCES crm_customer (customer_id),
    invoice_date        DATE        NOT NULL,
    business_date       DATE        NOT NULL,
    created_at          TIMESTAMP   NOT NULL,
    currency            CHAR(3)     NOT NULL,
    region_code         CHAR(1)     NOT NULL,
    gross_amount_cents  INTEGER     NOT NULL,
    discount_cents      INTEGER     NOT NULL,
    tax_cents           INTEGER     NOT NULL,
    status              VARCHAR(8)  NOT NULL        -- ISSUED, VOID, TEST
);
CREATE INDEX ix_invoice_bd ON billing_invoice (business_date);

CREATE TABLE billing_payment (
    payment_id     INTEGER      PRIMARY KEY,
    invoice_id     INTEGER      NOT NULL REFERENCES billing_invoice (invoice_id),
    customer_id    INTEGER      NOT NULL,
    paid_at        TIMESTAMP    NOT NULL,
    business_date  DATE         NOT NULL,
    amount_cents   INTEGER      NOT NULL,
    method_code    VARCHAR(4)   NOT NULL           -- CARD, ACH, CASH, WALL
);
CREATE INDEX ix_payment_bd ON billing_payment (business_date);
