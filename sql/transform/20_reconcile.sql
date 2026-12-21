-- 20_reconcile: deterministic matching on stable references (txn_id / refund_id / bank_reference) + amount + currency. No fuzzy matching:
-- anything that does not match by rule is classified and placed in analytics.exception for a human; nothing is auto-resolved.
--
-- TRANSACTION-GRAIN CLASSIFICATION (exactly one class per transaction; first rule that applies wins):
--   NOT_SETTLEABLE        status is FAILED / PENDING / REVERSED and no settlement line exists
--   UNEXPECTED_SETTLEMENT status is not settleable but a SALE line exists
--   NOT_YET_DUE           settleable, expected settlement date >= as_of and amount not (fully) settled yet
--   UNMATCHED_MISSING     settleable, due (expected date < as_of), no SALE line at all
--   DUPLICATE_LINE        an identical SALE line (same txn, batch, amount, fee) appears more than once; unresolved for a human
--   PARTIAL_SETTLEMENT    de-duplicated settled gross < amount - tolerance
--   OVER_SETTLED          de-duplicated settled gross > amount + tolerance
--   FEE_MISMATCH          |actual fee - fee-rule expected fee| > fee tolerance
--   LATE_SETTLEMENT       amount and fee ok, last line settled after the expected date
--   MATCHED_WITHIN_TOLERANCE  amount differs from captured by 0 < diff <= tolerance (or fee differs within fee tolerance)
--   MATCHED_EXACT         amount and fee equal, on time
CREATE OR REPLACE FUNCTION analytics.run_reconciliation(p_as_of date, p_amount_tol numeric DEFAULT 0.05, p_fee_tol numeric DEFAULT 0.05) RETURNS bigint
LANGUAGE plpgsql AS $fn$
DECLARE v_run bigint; v_t0 timestamptz := clock_timestamp();
BEGIN
  TRUNCATE analytics.recon_txn, analytics.recon_line, analytics.recon_refund, analytics.recon_batch, analytics.recon_bank_entry, analytics.exception;

  -- Line level: classify each settlement line (grain = settlement line).
  INSERT INTO analytics.recon_line (line_id, line_class, reason_code)
  SELECT l.line_id,
         CASE WHEN l.line_type = 'REFUND' THEN CASE WHEN r.refund_id IS NULL THEN 'ORPHAN_LINE' ELSE 'REFUND_LINE' END
              WHEN p.txn_id IS NULL THEN 'ORPHAN_LINE'
              WHEN row_number() OVER (PARTITION BY l.txn_id, l.batch_id, l.line_type, l.gross_amount, l.fee_amount ORDER BY l.line_id) > 1 THEN 'DUPLICATE_EXTRA'
              ELSE 'ALLOCATED' END,
         CASE WHEN l.line_type = 'REFUND' AND r.refund_id IS NULL THEN 'REFUND_NOT_IN_REFUND_SOURCE'
              WHEN l.line_type = 'SALE' AND p.txn_id IS NULL THEN CASE WHEN EXISTS (SELECT 1 FROM quarantine.rejected_record q WHERE q.source_table = 'transactions' AND q.source_key = l.txn_id)
                   THEN 'TXN_QUARANTINED' ELSE 'TXN_NOT_IN_SOURCE' END END
  FROM analytics.fact_settlement_line l
  LEFT JOIN analytics.fact_payment p ON p.txn_id = l.txn_id
  LEFT JOIN analytics.fact_refund r ON r.refund_id = l.refund_id
  WHERE l.settlement_date <= p_as_of;

  -- Transaction level: aggregate split lines first (1:N), never join lines to transactions row by row.
  INSERT INTO analytics.recon_txn
  SELECT x.txn_id,
    CASE WHEN NOT s.is_settleable AND x.n_lines = 0 THEN 'NOT_SETTLEABLE'
         WHEN NOT s.is_settleable THEN 'UNEXPECTED_SETTLEMENT'
         WHEN x.n_lines = 0 THEN CASE WHEN x.expected_settlement_date < p_as_of THEN 'UNMATCHED_MISSING' ELSE 'NOT_YET_DUE' END
         WHEN x.n_dup > 0 THEN 'DUPLICATE_LINE'
         WHEN x.gross_alloc < x.amount - p_amount_tol THEN CASE WHEN x.expected_settlement_date < p_as_of THEN 'PARTIAL_SETTLEMENT' ELSE 'NOT_YET_DUE' END
         WHEN x.gross_alloc > x.amount + p_amount_tol THEN 'OVER_SETTLED'
         WHEN abs(x.fee_alloc - coalesce(x.expected_fee, x.fee_alloc)) > p_fee_tol THEN 'FEE_MISMATCH'
         WHEN x.last_date > x.expected_settlement_date THEN 'LATE_SETTLEMENT'
         WHEN x.gross_alloc = x.amount AND x.fee_alloc = coalesce(x.expected_fee, x.fee_alloc) THEN 'MATCHED_EXACT'
         ELSE 'MATCHED_WITHIN_TOLERANCE' END,
    x.n_lines, x.n_dup, x.gross_alloc, x.fee_alloc, x.expected_fee,
    CASE WHEN NOT s.is_settleable THEN 0 WHEN x.expected_settlement_date >= p_as_of AND x.gross_alloc < x.amount THEN 0 ELSE x.amount - x.gross_alloc END,
    CASE WHEN x.n_lines > 0 AND x.expected_fee IS NOT NULL THEN x.fee_alloc - x.expected_fee END,
    x.last_date,
    CASE WHEN x.last_date > x.expected_settlement_date THEN (SELECT a.bd_seq - b.next_bd_seq FROM analytics.dim_date a, analytics.dim_date b WHERE a.date_key = x.last_date AND b.date_key = x.expected_settlement_date) END,
    (s.is_settleable AND x.expected_settlement_date < p_as_of)
  FROM (SELECT p.*, coalesce(a.n_lines,0) AS n_lines, coalesce(a.n_dup,0) AS n_dup, coalesce(a.gross_alloc,0) AS gross_alloc, coalesce(a.fee_alloc,0) AS fee_alloc, a.last_date
        FROM analytics.fact_payment p
        LEFT JOIN (SELECT l.txn_id, count(*) AS n_lines, count(*) FILTER (WHERE rl.line_class = 'DUPLICATE_EXTRA') AS n_dup,
                          coalesce(sum(l.gross_amount) FILTER (WHERE rl.line_class = 'ALLOCATED'), 0) AS gross_alloc,
                          coalesce(sum(l.fee_amount) FILTER (WHERE rl.line_class = 'ALLOCATED'), 0) AS fee_alloc, max(l.settlement_date) AS last_date
                   FROM analytics.fact_settlement_line l JOIN analytics.recon_line rl USING (line_id)
                   WHERE l.line_type = 'SALE' AND rl.line_class IN ('ALLOCATED','DUPLICATE_EXTRA') GROUP BY l.txn_id) a USING (txn_id)
        WHERE p.business_date <= p_as_of) x
  JOIN analytics.dim_status s ON s.status = x.status;

  -- Refunds: expected to appear as a negative REFUND line carrying the refund_id.
  INSERT INTO analytics.recon_refund
  SELECT r.refund_id,
         CASE WHEN a.n IS NULL THEN CASE WHEN r.expected_settlement_date < p_as_of THEN 'REFUND_NOT_DEDUCTED' ELSE 'REFUND_NOT_YET_DUE' END
              WHEN abs(-a.s - r.amount) <= p_amount_tol THEN 'REFUND_MATCHED' ELSE 'REFUND_AMOUNT_MISMATCH' END,
         coalesce(-a.s, 0)
  FROM analytics.fact_refund r
  LEFT JOIN (SELECT refund_id, count(*) n, sum(gross_amount) s FROM analytics.fact_settlement_line WHERE line_type = 'REFUND' AND settlement_date <= p_as_of GROUP BY refund_id) a USING (refund_id)
  WHERE r.business_date <= p_as_of;

  -- Bank: each settlement batch should produce one bank credit equal to the sum of its line nets (sales - fees - refunds, duplicates and orphans included, because the bank pays what the file says).
  INSERT INTO analytics.recon_batch
  SELECT b.batch_id,
         CASE WHEN coalesce(k.n,0) = 0 THEN CASE WHEN b.settlement_date < p_as_of THEN 'BANK_MISSING' ELSE 'BANK_NOT_YET_DUE' END
              WHEN k.n > 1 THEN 'BANK_DUPLICATE_ENTRY'
              WHEN abs(k.s - n.s) <= p_amount_tol THEN 'BANK_MATCHED' ELSE 'BANK_AMOUNT_MISMATCH' END,
         n.s, k.s, coalesce(k.n,0), CASE WHEN k.n > 0 THEN k.s - n.s END,
         CASE WHEN k.n = 1 THEN (SELECT a.bd_seq - c.next_bd_seq FROM analytics.dim_date a, analytics.dim_date c WHERE a.date_key = k.vd AND c.date_key = b.settlement_date) END
  FROM analytics.settlement_batch b
  JOIN (SELECT batch_id, sum(net_amount) s FROM analytics.fact_settlement_line GROUP BY batch_id) n USING (batch_id)
  LEFT JOIN (SELECT reference, count(*) n, sum(amount) s, max(value_date) vd FROM analytics.fact_bank_ledger GROUP BY reference) k ON k.reference = b.bank_reference
  WHERE b.settlement_date <= p_as_of;
  INSERT INTO analytics.recon_bank_entry
  SELECT e.entry_id, CASE WHEN b.batch_id IS NULL THEN 'UNEXPECTED_BANK_ENTRY' ELSE 'MATCHED_TO_BATCH' END
  FROM analytics.fact_bank_ledger e LEFT JOIN analytics.settlement_batch b ON b.bank_reference = e.reference WHERE e.value_date <= p_as_of;

  -- Review queue.
  INSERT INTO analytics.exception
  SELECT 'EXC-TXN-' || t.txn_id, t.classification, 'TRANSACTION', t.txn_id, p.processor_id, p.merchant_id, p.currency,
         CASE t.classification WHEN 'DUPLICATE_LINE' THEN (SELECT sum(l.gross_amount) FROM analytics.fact_settlement_line l JOIN analytics.recon_line rl USING (line_id) WHERE l.txn_id = t.txn_id AND rl.line_class = 'DUPLICATE_EXTRA')
              WHEN 'FEE_MISMATCH' THEN t.fee_variance WHEN 'LATE_SETTLEMENT' THEN 0 WHEN 'OVER_SETTLED' THEN -t.variance_amount ELSE t.variance_amount END,
         p.expected_settlement_date, p_as_of - p.expected_settlement_date, NULL, 'MEDIUM', 'NEEDS_REVIEW',
         t.classification, CASE t.classification
           WHEN 'UNMATCHED_MISSING' THEN 'Due for settlement but no settlement line references this transaction'
           WHEN 'PARTIAL_SETTLEMENT' THEN 'Settled amount is below the captured amount beyond tolerance; balance not received'
           WHEN 'OVER_SETTLED' THEN 'Settled amount exceeds the captured amount beyond tolerance'
           WHEN 'FEE_MISMATCH' THEN 'Fee charged differs from the fee agreement effective on the transaction date'
           WHEN 'DUPLICATE_LINE' THEN 'Identical settlement line appears more than once for this transaction'
           WHEN 'LATE_SETTLEMENT' THEN 'Settled after the expected business-day lag; amount and fee are correct'
           WHEN 'UNEXPECTED_SETTLEMENT' THEN 'Settlement line exists for a transaction that is not in a settleable status' END
  FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
  WHERE t.classification IN ('UNMATCHED_MISSING','PARTIAL_SETTLEMENT','OVER_SETTLED','FEE_MISMATCH','DUPLICATE_LINE','LATE_SETTLEMENT','UNEXPECTED_SETTLEMENT');
  INSERT INTO analytics.exception
  SELECT 'EXC-LINE-' || l.line_id, 'ORPHAN_LINE', 'SETTLEMENT_LINE', l.line_id, l.processor_id, NULL, l.currency, l.gross_amount, l.settlement_date, p_as_of - l.settlement_date, NULL, 'MEDIUM', 'NEEDS_REVIEW',
         rl.reason_code, 'Settlement line references a transaction/refund that is not in the validated source (' || rl.reason_code || ')'
  FROM analytics.recon_line rl JOIN analytics.fact_settlement_line l USING (line_id) WHERE rl.line_class = 'ORPHAN_LINE';
  INSERT INTO analytics.exception
  SELECT 'EXC-RFD-' || r.refund_id, r.classification, 'REFUND', r.refund_id, p.processor_id, p.merchant_id, f.currency,
         f.amount - r.settled_amount, f.expected_settlement_date, p_as_of - f.expected_settlement_date, NULL, 'MEDIUM', 'NEEDS_REVIEW', r.classification,
         'Refund owed to the customer is not (fully) reflected as a deduction in settlement'
  FROM analytics.recon_refund r JOIN analytics.fact_refund f USING (refund_id) JOIN analytics.fact_payment p ON p.txn_id = f.txn_id
  WHERE r.classification IN ('REFUND_NOT_DEDUCTED','REFUND_AMOUNT_MISMATCH');
  INSERT INTO analytics.exception
  SELECT 'EXC-BAT-' || r.batch_id, r.classification, 'SETTLEMENT_BATCH', r.batch_id, b.processor_id, NULL, b.currency, coalesce(r.difference, -r.batch_net), b.settlement_date, p_as_of - b.settlement_date, NULL, 'MEDIUM', 'NEEDS_REVIEW',
         r.classification, CASE r.classification WHEN 'BANK_MISSING' THEN 'No bank credit found for this settlement batch reference'
           WHEN 'BANK_AMOUNT_MISMATCH' THEN 'Bank credit differs from the batch net amount' ELSE 'More than one bank credit for this batch reference' END
  FROM analytics.recon_batch r JOIN analytics.settlement_batch b USING (batch_id) WHERE r.classification IN ('BANK_MISSING','BANK_AMOUNT_MISMATCH','BANK_DUPLICATE_ENTRY');
  INSERT INTO analytics.exception
  SELECT 'EXC-BNK-' || e.entry_id, 'UNEXPECTED_BANK_ENTRY', 'BANK_ENTRY', e.entry_id, NULL, NULL, e.currency, e.amount, e.value_date, p_as_of - e.value_date, NULL, 'MEDIUM', 'NEEDS_REVIEW',
         'NO_MATCHING_BATCH', 'Bank credit has no settlement batch with this reference'
  FROM analytics.recon_bank_entry r JOIN analytics.fact_bank_ledger e USING (entry_id) WHERE r.classification = 'UNEXPECTED_BANK_ENTRY';

  UPDATE analytics.exception SET
     aging_bucket = CASE WHEN age_days <= 0 THEN '0 (not overdue)' WHEN age_days <= 3 THEN '1-3 days' WHEN age_days <= 7 THEN '4-7 days' WHEN age_days <= 14 THEN '8-14 days' WHEN age_days <= 30 THEN '15-30 days' ELSE '31+ days' END,
     severity = CASE WHEN exception_type = 'LATE_SETTLEMENT' THEN 'LOW' WHEN abs(impact_amount) >= CASE currency WHEN 'USD' THEN 50 ELSE 5000 END THEN 'HIGH' ELSE 'MEDIUM' END,
     queue_status = CASE WHEN exception_type = 'LATE_SETTLEMENT' THEN 'MONITOR' ELSE 'NEEDS_REVIEW' END;

  INSERT INTO analytics.recon_run (as_of, amount_tolerance, fee_tolerance, n_txn, n_lines, n_batches, n_exceptions)
  SELECT p_as_of, p_amount_tol, p_fee_tol, (SELECT count(*) FROM analytics.recon_txn), (SELECT count(*) FROM analytics.recon_line), (SELECT count(*) FROM analytics.recon_batch), (SELECT count(*) FROM analytics.exception)
  RETURNING run_id INTO v_run;
  UPDATE analytics.recon_run SET duration_ms = (extract(epoch FROM clock_timestamp() - v_t0) * 1000)::int WHERE run_id = v_run;
  RETURN v_run;
END $fn$;
