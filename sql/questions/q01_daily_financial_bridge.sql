-- Q01 Daily financial bridge. Grain: transaction business_date x currency (never mixes currencies).
-- Bridge: due captured amount = settled gross (de-duplicated) + missing + partial shortfall - over-settled excess + tolerance differences.
SELECT p.business_date, p.currency,
       sum(p.amount) FILTER (WHERE t.is_due)                                                        AS captured_due,
       sum(t.gross_allocated) FILTER (WHERE t.is_due)                                               AS settled_gross,
       sum(t.variance_amount) FILTER (WHERE t.classification = 'UNMATCHED_MISSING')                 AS missing,
       sum(t.variance_amount) FILTER (WHERE t.classification = 'PARTIAL_SETTLEMENT')                AS partial_shortfall,
       sum(t.variance_amount) FILTER (WHERE t.classification = 'OVER_SETTLED')                      AS over_settled,
       sum(t.variance_amount) FILTER (WHERE t.classification NOT IN ('UNMATCHED_MISSING','PARTIAL_SETTLEMENT','OVER_SETTLED') AND t.is_due) AS other_small_differences,
       sum(t.variance_amount) FILTER (WHERE t.is_due)                                               AS total_variance
FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id)
GROUP BY 1, 2 HAVING sum(p.amount) FILTER (WHERE t.is_due) IS NOT NULL ORDER BY 1, 2;
