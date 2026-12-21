-- Q11 Reconciliation %. Denominator (documented): settleable transactions that are DUE (expected settlement date < as-of). NOT_YET_DUE and non-settleable transactions are excluded.
-- Numerator: MATCHED_EXACT + MATCHED_WITHIN_TOLERANCE. LATE_SETTLEMENT is NOT counted as matched: it is an open timing exception.
SELECT p.processor_id, p.currency, count(*) AS due_txns,
       count(*) FILTER (WHERE t.classification IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) AS matched_txns,
       round(100.0 * count(*) FILTER (WHERE t.classification IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) / count(*), 2) AS recon_rate_count_pct,
       sum(p.amount) AS due_value, sum(p.amount) FILTER (WHERE t.classification IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) AS matched_value,
       round(100.0 * sum(p.amount) FILTER (WHERE t.classification IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) / sum(p.amount), 2) AS recon_rate_value_pct
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id) WHERE t.is_due GROUP BY 1, 2 ORDER BY 1, 2;
