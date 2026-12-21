-- 001: layers. raw = text copies of source extracts; staging = typed + validated; analytics = dimensional model + recon.
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS quarantine;

CREATE TABLE IF NOT EXISTS raw.load_log (
    table_name text PRIMARY KEY, file_sha256 text NOT NULL, row_count bigint NOT NULL, loaded_at timestamptz NOT NULL DEFAULT now());

-- Raw tables: every column is text so that nothing can be rejected at load time (immutable source copy).
CREATE TABLE IF NOT EXISTS raw.processors (processor_id text, processor_name text, settlement_lag_bd text);
CREATE TABLE IF NOT EXISTS raw.methods (method text, method_name text);
CREATE TABLE IF NOT EXISTS raw.merchants (merchant_id text, merchant_name text, category text, region text, processor_id text, currency text);
CREATE TABLE IF NOT EXISTS raw.fee_rules (fee_rule_id text, processor_id text, method text, currency text, effective_from text, effective_to text, fee_bps text, fixed_fee text);
CREATE TABLE IF NOT EXISTS raw.holidays (holiday_date text, holiday_name text);
CREATE TABLE IF NOT EXISTS raw.transactions (row_no bigserial, txn_id text, merchant_id text, method text, currency text, amount text, created_at text, status text, failure_reason text);
CREATE TABLE IF NOT EXISTS raw.refunds (row_no bigserial, refund_id text, txn_id text, amount text, currency text, refunded_at text, refund_type text);
CREATE TABLE IF NOT EXISTS raw.disputes (row_no bigserial, dispute_id text, txn_id text, amount text, currency text, opened_at text, outcome text);
CREATE TABLE IF NOT EXISTS raw.settlement_batches (batch_id text, processor_id text, currency text, settlement_date text, bank_reference text);
CREATE TABLE IF NOT EXISTS raw.settlement_lines (row_no bigserial, line_id text, batch_id text, txn_id text, refund_id text, line_type text, gross_amount text, fee_amount text, net_amount text);
CREATE TABLE IF NOT EXISTS raw.bank_ledger (row_no bigserial, entry_id text, value_date text, currency text, amount text, reference text, description text);

CREATE TABLE IF NOT EXISTS quarantine.rejected_record (
    id bigserial PRIMARY KEY, source_table text NOT NULL, source_key text, reason_code text NOT NULL,
    action text NOT NULL CHECK (action IN ('QUARANTINED','DEDUPED_KEPT_ONE')), raw_row jsonb NOT NULL);
