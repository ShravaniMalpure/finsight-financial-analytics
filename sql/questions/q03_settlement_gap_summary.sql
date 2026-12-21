-- Q03 Settlement gap summary. Grain: processor x currency x classification (mutually exclusive classes, so counts and amounts add up).
SELECT p.processor_id, p.currency, t.classification, count(*) AS txns, sum(p.amount) AS captured_amount, sum(t.gross_allocated) AS settled_gross, sum(t.variance_amount) AS variance
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
