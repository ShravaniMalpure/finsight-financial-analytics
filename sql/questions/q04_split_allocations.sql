-- Q04 Split allocations: transactions settled through more than one line, with de-duplicated allocation vs captured amount. Grain: transaction.
SELECT p.txn_id, p.currency, p.amount, t.n_lines, t.n_duplicate_lines, t.gross_allocated, t.classification, t.last_settlement_date
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
WHERE t.n_lines - t.n_duplicate_lines > 1 ORDER BY p.amount DESC, p.txn_id LIMIT 200;
