-- Q05 Exception ranking and aging as of the reconciliation as-of date. Grain: exception type x currency x aging bucket. Ranked by absolute impact.
SELECT e.currency, e.exception_type, e.aging_bucket, count(*) AS exceptions, sum(e.impact_amount) AS impact_amount,
       rank() OVER (PARTITION BY e.currency ORDER BY sum(abs(e.impact_amount)) DESC) AS impact_rank
FROM analytics.exception e GROUP BY 1, 2, 3 ORDER BY 1, impact_rank, 3;
