-- Q06 Failure reasons by method. Grain: method x reason. Share is of FAILED attempts for that method.
SELECT p.method, p.failure_reason, count(*) AS failed, sum(p.amount) AS failed_value, p.currency,
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY p.method, p.currency), 1) AS share_of_method_failures_pct
FROM analytics.fact_payment p WHERE p.status = 'FAILED' GROUP BY p.method, p.failure_reason, p.currency ORDER BY p.currency, p.method, failed DESC;
