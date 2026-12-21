-- Q13 Merchants ranked by unresolved variance. Grain: merchant x currency. Only merchants with at least 100 due transactions (avoids ranking tiny samples).
SELECT m.merchant_id, m.merchant_name, p.currency, count(*) AS due_txns, count(*) FILTER (WHERE t.classification NOT IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) AS exception_txns,
       round(100.0 * count(*) FILTER (WHERE t.classification NOT IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) / count(*), 2) AS exception_rate_pct,
       sum(t.variance_amount) AS unresolved_variance
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id) JOIN analytics.dim_merchant m USING (merchant_id)
WHERE t.is_due GROUP BY 1, 2, 3 HAVING count(*) >= 100 ORDER BY unresolved_variance DESC LIMIT 25;
