-- Q14 Dispute rate (dispute data exists in this dataset). Denominator: SUCCESS+REFUNDED transactions. Grain: method x currency. Dispute amounts are not netted against settlement here.
SELECT p.method, p.currency, count(*) FILTER (WHERE s.is_settleable) AS successful_txns, count(d.dispute_id) AS disputes,
       round(100.0 * count(d.dispute_id) / nullif(count(*) FILTER (WHERE s.is_settleable), 0), 3) AS dispute_rate_pct,
       count(*) FILTER (WHERE d.outcome = 'OPEN') AS open_disputes
FROM analytics.fact_payment p JOIN analytics.dim_status s USING (status) LEFT JOIN analytics.fact_dispute d USING (txn_id) GROUP BY 1, 2 ORDER BY 1, 2;
