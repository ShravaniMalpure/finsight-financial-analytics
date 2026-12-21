-- 10_build: raw -> staging -> analytics. Safe to re-run: it rebuilds everything derived from raw inside one transaction (idempotent).
CREATE OR REPLACE FUNCTION staging.try_num(t text) RETURNS numeric LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN IF t ~ '^-?[0-9]+(\.[0-9]+)?$' THEN RETURN t::numeric; END IF; RETURN NULL; END $$;
CREATE OR REPLACE FUNCTION staging.try_ts(t text) RETURNS timestamptz LANGUAGE plpgsql STABLE AS $$
BEGIN RETURN t::timestamptz; EXCEPTION WHEN others THEN RETURN NULL; END $$;
CREATE OR REPLACE FUNCTION staging.try_date(t text) RETURNS date LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN RETURN t::date; EXCEPTION WHEN others THEN RETURN NULL; END $$;

CREATE OR REPLACE FUNCTION analytics.build_from_raw() RETURNS void LANGUAGE plpgsql AS $fn$
BEGIN
  TRUNCATE analytics.recon_txn, analytics.recon_line, analytics.recon_refund, analytics.recon_batch, analytics.recon_bank_entry, analytics.exception,
           analytics.fact_dispute, analytics.fact_refund, analytics.fact_settlement_line, analytics.settlement_batch, analytics.fact_bank_ledger,
           analytics.fact_payment, analytics.fee_rule, analytics.dim_merchant, analytics.dim_method, analytics.dim_processor, analytics.dim_date,
           quarantine.rejected_record RESTART IDENTITY;

  INSERT INTO analytics.dim_processor SELECT processor_id, processor_name, settlement_lag_bd::int FROM raw.processors;
  INSERT INTO analytics.dim_method SELECT method, method_name FROM raw.methods;
  INSERT INTO analytics.dim_merchant SELECT merchant_id, merchant_name, category, region, processor_id, currency FROM raw.merchants;
  INSERT INTO analytics.fee_rule SELECT fee_rule_id, processor_id, method, currency, effective_from::date, effective_to::date, fee_bps::int, fixed_fee::numeric FROM raw.fee_rules;

  -- Date dimension with business-day sequence. Range: 60 days before the first transaction to 120 days after the last data point.
  INSERT INTO analytics.dim_date
  WITH rng AS (SELECT (min(d) - 60) AS lo, (greatest(max(d), current_date) + 120) AS hi FROM (
                 SELECT staging.try_ts(created_at)::date AS d FROM raw.transactions WHERE staging.try_ts(created_at) IS NOT NULL
                 UNION ALL SELECT staging.try_date(settlement_date) FROM raw.settlement_batches) x),
  days AS (SELECT g::date AS d FROM rng, generate_series(rng.lo, rng.hi, interval '1 day') g),
  flagged AS (SELECT d, (extract(isodow FROM d) < 6 AND d NOT IN (SELECT holiday_date::date FROM raw.holidays)) AS bd FROM days),
  seq AS (SELECT d, bd, sum(bd::int) OVER (ORDER BY d) AS s FROM flagged)
  SELECT d, extract(year FROM d)::int, extract(month FROM d)::int, date_trunc('month', d)::date, date_trunc('week', d)::date, to_char(d, 'Dy'),
         bd, s::int, (CASE WHEN bd THEN s ELSE s + 1 END)::int FROM seq;

  -- ---------- transactions: parse, validate, de-duplicate ----------
  CREATE TEMP TABLE tx ON COMMIT DROP AS
  SELECT t.row_no, t.txn_id, t.merchant_id, t.method, t.currency, staging.try_num(t.amount) AS amt, staging.try_ts(t.created_at) AS ts, t.status, nullif(t.failure_reason,'') AS failure_reason,
         md5(concat_ws('|', t.txn_id, t.merchant_id, t.method, t.currency, t.amount, t.created_at, t.status, t.failure_reason)) AS sig,
         CASE WHEN coalesce(t.txn_id,'') = '' THEN 'MISSING_TXN_ID'
              WHEN staging.try_num(t.amount) IS NULL THEN 'BAD_AMOUNT'
              WHEN staging.try_num(t.amount) <= 0 THEN 'NON_POSITIVE_AMOUNT'
              WHEN staging.try_ts(t.created_at) IS NULL THEN 'BAD_TIMESTAMP'
              WHEN t.currency NOT IN ('INR','USD') THEN 'UNKNOWN_CURRENCY'
              WHEN coalesce(t.merchant_id,'') = '' THEN 'MISSING_MERCHANT'
              WHEN t.merchant_id NOT IN (SELECT merchant_id FROM analytics.dim_merchant) THEN 'UNKNOWN_MERCHANT'
              WHEN t.method NOT IN (SELECT method FROM analytics.dim_method) THEN 'UNKNOWN_METHOD'
              WHEN t.status NOT IN (SELECT status FROM analytics.dim_status) THEN 'UNKNOWN_STATUS'
              WHEN t.currency <> (SELECT currency FROM analytics.dim_merchant m WHERE m.merchant_id = t.merchant_id) THEN 'CURRENCY_MERCHANT_MISMATCH'
         END AS reject
  FROM raw.transactions t;

  INSERT INTO quarantine.rejected_record (source_table, source_key, reason_code, action, raw_row)
  SELECT 'transactions', t.txn_id, t.reject, 'QUARANTINED', to_jsonb(r) - 'row_no' FROM tx t JOIN raw.transactions r USING (row_no) WHERE t.reject IS NOT NULL;

  CREATE TEMP TABLE tx_ok ON COMMIT DROP AS
  SELECT *, count(*) OVER (PARTITION BY txn_id) AS n_rows, (CASE WHEN min(sig) OVER (PARTITION BY txn_id) = max(sig) OVER (PARTITION BY txn_id) THEN 1 ELSE 2 END) AS n_sigs,
         row_number() OVER (PARTITION BY txn_id ORDER BY row_no) AS rn FROM tx WHERE reject IS NULL;

  INSERT INTO quarantine.rejected_record (source_table, source_key, reason_code, action, raw_row)
  SELECT 'transactions', t.txn_id, 'CONFLICTING_DUPLICATE_ID', 'QUARANTINED', to_jsonb(r) - 'row_no' FROM tx_ok t JOIN raw.transactions r USING (row_no) WHERE n_sigs > 1;
  INSERT INTO quarantine.rejected_record (source_table, source_key, reason_code, action, raw_row)
  SELECT 'transactions', t.txn_id, 'EXACT_DUPLICATE_ROW', 'DEDUPED_KEPT_ONE', to_jsonb(r) - 'row_no' FROM tx_ok t JOIN raw.transactions r USING (row_no) WHERE n_sigs = 1 AND rn > 1;

  INSERT INTO analytics.fact_payment (txn_id, merchant_id, processor_id, method, currency, amount, created_at_utc, business_date, status, failure_reason)
  SELECT t.txn_id, t.merchant_id, m.processor_id, t.method, t.currency, t.amt, t.ts, (t.ts AT TIME ZONE 'Asia/Kolkata')::date, t.status, t.failure_reason
  FROM tx_ok t JOIN analytics.dim_merchant m USING (merchant_id) WHERE n_sigs = 1 AND rn = 1;

  UPDATE analytics.fact_payment p SET
      expected_settlement_date = analytics.add_business_days(p.business_date, d.settlement_lag_bd),
      expected_fee = (SELECT round(p.amount * f.fee_bps / 10000.0 + f.fixed_fee, 2) FROM analytics.fee_rule f
                      WHERE f.processor_id = p.processor_id AND f.method = p.method AND f.currency = p.currency AND p.business_date BETWEEN f.effective_from AND f.effective_to)
  FROM analytics.dim_processor d WHERE d.processor_id = p.processor_id;

  -- ---------- refunds & disputes ----------
  INSERT INTO quarantine.rejected_record (source_table, source_key, reason_code, action, raw_row)
  SELECT 'refunds', r.refund_id,
         CASE WHEN staging.try_num(r.amount) IS NULL OR staging.try_num(r.amount) <= 0 THEN 'BAD_AMOUNT'
              WHEN staging.try_ts(r.refunded_at) IS NULL THEN 'BAD_TIMESTAMP'
              WHEN p.txn_id IS NULL THEN 'ORPHAN_REFUND'
              WHEN p.currency <> r.currency THEN 'CURRENCY_MISMATCH'
              WHEN staging.try_num(r.amount) > p.amount THEN 'REFUND_EXCEEDS_TRANSACTION' END, 'QUARANTINED', to_jsonb(r) - 'row_no'
  FROM raw.refunds r LEFT JOIN analytics.fact_payment p USING (txn_id)
  WHERE staging.try_num(r.amount) IS NULL OR staging.try_num(r.amount) <= 0 OR staging.try_ts(r.refunded_at) IS NULL OR p.txn_id IS NULL OR p.currency <> r.currency OR staging.try_num(r.amount) > p.amount;
  INSERT INTO analytics.fact_refund
  SELECT r.refund_id, r.txn_id, r.amount::numeric, r.currency, r.refunded_at::timestamptz, (r.refunded_at::timestamptz AT TIME ZONE 'Asia/Kolkata')::date, r.refund_type, NULL
  FROM raw.refunds r JOIN analytics.fact_payment p USING (txn_id)
  WHERE staging.try_num(r.amount) > 0 AND staging.try_ts(r.refunded_at) IS NOT NULL AND p.currency = r.currency AND r.amount::numeric <= p.amount;
  UPDATE analytics.fact_refund f SET expected_settlement_date = analytics.add_business_days(f.business_date, d.settlement_lag_bd)
  FROM analytics.fact_payment p JOIN analytics.dim_processor d USING (processor_id) WHERE p.txn_id = f.txn_id;
  INSERT INTO analytics.fact_dispute SELECT d.dispute_id, d.txn_id, d.amount::numeric, d.currency, d.opened_at::timestamptz, d.outcome
  FROM raw.disputes d JOIN analytics.fact_payment p USING (txn_id) WHERE staging.try_num(d.amount) > 0 AND staging.try_ts(d.opened_at) IS NOT NULL;

  -- ---------- settlement batches, lines, bank ledger ----------
  INSERT INTO analytics.settlement_batch SELECT batch_id, processor_id, currency, settlement_date::date, bank_reference FROM raw.settlement_batches;
  INSERT INTO quarantine.rejected_record (source_table, source_key, reason_code, action, raw_row)
  SELECT 'settlement_lines', line_id, 'NET_NOT_GROSS_MINUS_FEE', 'QUARANTINED', to_jsonb(r) - 'row_no' FROM raw.settlement_lines r
  WHERE staging.try_num(gross_amount) IS NULL OR staging.try_num(fee_amount) IS NULL OR staging.try_num(net_amount) IS NULL
        OR staging.try_num(net_amount) <> staging.try_num(gross_amount) - staging.try_num(fee_amount);
  INSERT INTO analytics.fact_settlement_line
  SELECT l.line_id, l.batch_id, l.txn_id, nullif(l.refund_id,''), l.line_type, l.gross_amount::numeric, l.fee_amount::numeric, l.net_amount::numeric, b.settlement_date, b.processor_id, b.currency
  FROM raw.settlement_lines l JOIN analytics.settlement_batch b USING (batch_id)
  WHERE staging.try_num(l.gross_amount) IS NOT NULL AND staging.try_num(l.fee_amount) IS NOT NULL AND staging.try_num(l.net_amount) = staging.try_num(l.gross_amount) - staging.try_num(l.fee_amount);
  INSERT INTO analytics.fact_bank_ledger SELECT entry_id, value_date::date, currency, amount::numeric, reference, description FROM raw.bank_ledger WHERE staging.try_num(amount) IS NOT NULL;
END $fn$;
