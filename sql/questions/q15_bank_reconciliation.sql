-- Q15 Bank reconciliation of settlement batches. Grain: classification x currency.
SELECT b.currency, r.classification, count(*) AS batches, sum(r.batch_net) AS batch_net, sum(r.bank_amount) AS bank_amount, sum(r.difference) AS difference
FROM analytics.recon_batch r JOIN analytics.settlement_batch b USING (batch_id) GROUP BY 1, 2 ORDER BY 1, 2;
