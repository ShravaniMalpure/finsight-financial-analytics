-- Q12 Pending balances at as-of: PENDING-status payments and settleable payments not yet due. Grain: processor x currency x bucket.
SELECT p.processor_id, p.currency, CASE WHEN p.status = 'PENDING' THEN 'PENDING_STATUS' ELSE 'NOT_YET_DUE_FOR_SETTLEMENT' END AS bucket, count(*) AS txns, sum(p.amount) AS amount
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
WHERE p.status = 'PENDING' OR t.classification = 'NOT_YET_DUE' GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
