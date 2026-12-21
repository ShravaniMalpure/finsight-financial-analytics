-- 002: dimensional model. Money = NUMERIC(14,2). Currencies are never summed together (every report groups by currency).
-- Timestamps are timestamptz (UTC internally); business_date is the Asia/Kolkata calendar date.
CREATE TABLE analytics.dim_processor (processor_id text PRIMARY KEY, processor_name text NOT NULL, settlement_lag_bd int NOT NULL CHECK (settlement_lag_bd >= 0));
CREATE TABLE analytics.dim_method (method text PRIMARY KEY, method_name text NOT NULL);
CREATE TABLE analytics.dim_status (status text PRIMARY KEY, is_settleable boolean NOT NULL, sort_order int NOT NULL);
INSERT INTO analytics.dim_status VALUES ('SUCCESS',true,1),('REFUNDED',true,2),('PENDING',false,3),('FAILED',false,4),('REVERSED',false,5);
CREATE TABLE analytics.dim_merchant (merchant_id text PRIMARY KEY, merchant_name text NOT NULL, category text NOT NULL, region text NOT NULL,
    processor_id text NOT NULL REFERENCES analytics.dim_processor, currency text NOT NULL CHECK (currency IN ('INR','USD')));
CREATE TABLE analytics.dim_date (date_key date PRIMARY KEY, year int, month int, month_start date, week_start date, day_name text,
    is_business_day boolean NOT NULL, bd_seq int NOT NULL, next_bd_seq int NOT NULL);
CREATE INDEX ix_dim_date_bd ON analytics.dim_date (bd_seq) WHERE is_business_day;
CREATE TABLE analytics.fee_rule (fee_rule_id text PRIMARY KEY, processor_id text NOT NULL REFERENCES analytics.dim_processor,
    method text NOT NULL REFERENCES analytics.dim_method, currency text NOT NULL, effective_from date NOT NULL, effective_to date NOT NULL,
    fee_bps int NOT NULL CHECK (fee_bps >= 0), fixed_fee numeric(10,2) NOT NULL CHECK (fixed_fee >= 0), CHECK (effective_to >= effective_from));

-- Business-day arithmetic in SQL (mirrors finsight/calendar.py; tests compare the two).
CREATE FUNCTION analytics.add_business_days(d date, n int) RETURNS date LANGUAGE sql STABLE AS $$
    SELECT t.date_key FROM analytics.dim_date t
    WHERE t.is_business_day AND t.bd_seq = (SELECT next_bd_seq FROM analytics.dim_date WHERE date_key = d) + n $$;

CREATE TABLE analytics.fact_payment (   -- grain: one row per (valid, de-duplicated) transaction
    txn_id text PRIMARY KEY, merchant_id text NOT NULL REFERENCES analytics.dim_merchant, processor_id text NOT NULL REFERENCES analytics.dim_processor,
    method text NOT NULL REFERENCES analytics.dim_method, currency text NOT NULL, amount numeric(14,2) NOT NULL CHECK (amount > 0),
    created_at_utc timestamptz NOT NULL, business_date date NOT NULL REFERENCES analytics.dim_date, status text NOT NULL REFERENCES analytics.dim_status,
    failure_reason text, expected_settlement_date date, expected_fee numeric(14,2));
CREATE INDEX ix_fp_bdate ON analytics.fact_payment (business_date);
CREATE INDEX ix_fp_merchant ON analytics.fact_payment (merchant_id, business_date);

CREATE TABLE analytics.settlement_batch (batch_id text PRIMARY KEY, processor_id text NOT NULL REFERENCES analytics.dim_processor,
    currency text NOT NULL, settlement_date date NOT NULL, bank_reference text NOT NULL UNIQUE);
CREATE TABLE analytics.fact_settlement_line (  -- grain: one settlement allocation line. txn_id deliberately has NO foreign key: orphans must be storable.
    line_id text PRIMARY KEY, batch_id text NOT NULL REFERENCES analytics.settlement_batch, txn_id text NOT NULL, refund_id text,
    line_type text NOT NULL CHECK (line_type IN ('SALE','REFUND')), gross_amount numeric(14,2) NOT NULL, fee_amount numeric(14,2) NOT NULL,
    net_amount numeric(14,2) NOT NULL, settlement_date date NOT NULL, processor_id text NOT NULL, currency text NOT NULL,
    CONSTRAINT net_is_gross_minus_fee CHECK (net_amount = gross_amount - fee_amount));
CREATE INDEX ix_fsl_txn ON analytics.fact_settlement_line (txn_id);
CREATE INDEX ix_fsl_batch ON analytics.fact_settlement_line (batch_id);
CREATE TABLE analytics.fact_refund (refund_id text PRIMARY KEY, txn_id text NOT NULL REFERENCES analytics.fact_payment, amount numeric(14,2) NOT NULL CHECK (amount > 0),
    currency text NOT NULL, refunded_at_utc timestamptz NOT NULL, business_date date NOT NULL, refund_type text NOT NULL CHECK (refund_type IN ('FULL','PARTIAL')),
    expected_settlement_date date);
CREATE TABLE analytics.fact_dispute (dispute_id text PRIMARY KEY, txn_id text NOT NULL REFERENCES analytics.fact_payment, amount numeric(14,2) NOT NULL,
    currency text NOT NULL, opened_at_utc timestamptz NOT NULL, outcome text NOT NULL CHECK (outcome IN ('WON','LOST','OPEN')));
CREATE TABLE analytics.fact_bank_ledger (entry_id text PRIMARY KEY, value_date date NOT NULL, currency text NOT NULL, amount numeric(14,2) NOT NULL,
    reference text NOT NULL, description text);
CREATE INDEX ix_fbl_ref ON analytics.fact_bank_ledger (reference);

-- Reconciliation outputs (rebuilt by analytics.run_reconciliation; one snapshot for one as-of date)
CREATE TABLE analytics.recon_run (run_id bigserial PRIMARY KEY, as_of date NOT NULL, amount_tolerance numeric NOT NULL, fee_tolerance numeric NOT NULL,
    started_at timestamptz NOT NULL DEFAULT now(), duration_ms int, n_txn int, n_lines int, n_batches int, n_exceptions int);
CREATE TABLE analytics.recon_txn (txn_id text PRIMARY KEY REFERENCES analytics.fact_payment, classification text NOT NULL,
    n_lines int NOT NULL, n_duplicate_lines int NOT NULL, gross_allocated numeric(14,2) NOT NULL, fee_allocated numeric(14,2) NOT NULL,
    expected_fee numeric(14,2), variance_amount numeric(14,2) NOT NULL, fee_variance numeric(14,2), last_settlement_date date, late_bd int,
    is_due boolean NOT NULL);
CREATE TABLE analytics.recon_line (line_id text PRIMARY KEY REFERENCES analytics.fact_settlement_line, line_class text NOT NULL, reason_code text);
CREATE TABLE analytics.recon_refund (refund_id text PRIMARY KEY REFERENCES analytics.fact_refund, classification text NOT NULL, settled_amount numeric(14,2) NOT NULL);
CREATE TABLE analytics.recon_batch (batch_id text PRIMARY KEY REFERENCES analytics.settlement_batch, classification text NOT NULL, batch_net numeric(14,2) NOT NULL,
    bank_amount numeric(14,2), bank_entries int NOT NULL, difference numeric(14,2), bank_lag_bd int);
CREATE TABLE analytics.recon_bank_entry (entry_id text PRIMARY KEY REFERENCES analytics.fact_bank_ledger, classification text NOT NULL);
CREATE TABLE analytics.exception (   -- the review queue; every row is unresolved. Nothing is auto-closed.
    exception_id text PRIMARY KEY, exception_type text NOT NULL, entity_kind text NOT NULL, entity_id text NOT NULL, processor_id text, merchant_id text,
    currency text NOT NULL, impact_amount numeric(14,2) NOT NULL, due_date date, age_days int, aging_bucket text, severity text NOT NULL,
    queue_status text NOT NULL, reason_code text NOT NULL, reason_text text NOT NULL);
CREATE INDEX ix_exc_type ON analytics.exception (exception_type);
