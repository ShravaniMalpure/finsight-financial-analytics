-- Q02 Payment volume, value and success rate by method and month. Grain: month x method x currency.
-- Success rate = SUCCESS+REFUNDED / all attempts (PENDING counted as attempts). Effective fee rate = actual fee / settled gross on allocated sale lines.
SELECT p.currency, date_trunc('month', p.business_date)::date AS month, p.method,
       count(*) AS attempts, count(*) FILTER (WHERE s.is_settleable) AS successful,
       round(100.0 * count(*) FILTER (WHERE s.is_settleable) / count(*), 2) AS success_rate_pct,
       sum(p.amount) FILTER (WHERE s.is_settleable) AS captured_value,
       round(100.0 * sum(t.fee_allocated) / nullif(sum(t.gross_allocated) FILTER (WHERE t.n_lines > 0), 0), 3) AS effective_fee_rate_pct
FROM analytics.fact_payment p JOIN analytics.dim_status s USING (status) JOIN analytics.recon_txn t USING (txn_id)
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
