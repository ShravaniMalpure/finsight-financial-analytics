-- Q16 Transparent anomaly rule (not fraud detection): a processor-day is flagged when its unresolved-variance share of captured value exceeds
-- the trailing 28-day mean by more than 3 standard deviations (needs >= 14 prior days). Grain: processor x currency x business_date.
WITH d AS (SELECT p.processor_id, p.currency, p.business_date, sum(p.amount) FILTER (WHERE t.is_due) AS due_value,
                  coalesce(sum(t.variance_amount) FILTER (WHERE t.classification IN ('UNMATCHED_MISSING','PARTIAL_SETTLEMENT')), 0) AS gap
           FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id) GROUP BY 1, 2, 3 HAVING sum(p.amount) FILTER (WHERE t.is_due) > 0),
r AS (SELECT *, gap / due_value AS gap_ratio FROM d),
s AS (SELECT *, avg(gap_ratio) OVER w AS m, stddev_samp(gap_ratio) OVER w AS sd, count(*) OVER w AS n
      FROM r WINDOW w AS (PARTITION BY processor_id, currency ORDER BY business_date ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING))
SELECT processor_id, currency, business_date, due_value, gap, round(gap_ratio, 4) AS gap_ratio, round(m, 4) AS trailing_mean, round(sd, 4) AS trailing_sd
FROM s WHERE n >= 14 AND sd > 0 AND gap_ratio > m + 3 * sd ORDER BY gap_ratio DESC LIMIT 100;
