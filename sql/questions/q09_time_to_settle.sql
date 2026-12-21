-- Q09 Time to settle (calendar days from transaction business date to last settlement line). Grain: processor. Settled, non-exceptional-amount transactions only.
SELECT p.processor_id, count(*) AS settled_txns,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY t.last_settlement_date - p.business_date) AS median_days,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY t.last_settlement_date - p.business_date) AS p95_days,
       max(t.last_settlement_date - p.business_date) AS max_days
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
WHERE t.n_lines > 0 AND t.classification IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE','LATE_SETTLEMENT') GROUP BY 1 ORDER BY 1;
