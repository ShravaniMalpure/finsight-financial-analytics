-- Q08 Fee agreement check. Grain: processor x method x currency. Compares actual fee on allocated lines with the fee-rule expectation.
SELECT p.processor_id, p.method, p.currency, count(*) AS settled_txns, sum(t.expected_fee) AS expected_fee, sum(t.fee_allocated) AS actual_fee,
       sum(t.fee_variance) AS fee_variance, count(*) FILTER (WHERE t.classification = 'FEE_MISMATCH') AS mismatched_txns,
       round(100.0 * count(*) FILTER (WHERE t.classification = 'FEE_MISMATCH') / count(*), 2) AS mismatch_rate_pct
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
WHERE t.n_lines > 0 AND t.classification NOT IN ('DUPLICATE_LINE','PARTIAL_SETTLEMENT','OVER_SETTLED')
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
