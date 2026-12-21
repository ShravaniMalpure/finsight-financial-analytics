-- Q07 Rolling 7-day captured value and failure rate. Grain: business_date x currency; the window is the 7 calendar days ending on the row's date (RANGE frame, so gaps do not distort it).
WITH d AS (SELECT business_date, currency, count(*) AS attempts, count(*) FILTER (WHERE status = 'FAILED') AS failed,
                  sum(amount) FILTER (WHERE status IN ('SUCCESS','REFUNDED')) AS captured
           FROM analytics.fact_payment GROUP BY 1, 2)
SELECT business_date, currency, attempts, failed, captured,
       sum(captured) OVER w AS captured_7d, round(100.0 * sum(failed) OVER w / sum(attempts) OVER w, 2) AS failure_rate_7d_pct
FROM d WINDOW w AS (PARTITION BY currency ORDER BY business_date RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW) ORDER BY currency, business_date;
