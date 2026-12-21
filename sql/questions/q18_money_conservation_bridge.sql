-- Q18 Money conservation across ALL settlement lines up to as-of. Each line has exactly one class, so class totals must add to the file total.
-- file net = allocated sales - fees on allocated + duplicates (paid twice) + orphan lines + refund deductions. Grain: currency x line class.
SELECT l.currency, rl.line_class, count(*) AS lines, sum(l.gross_amount) AS gross, sum(l.fee_amount) AS fees, sum(l.net_amount) AS net
FROM analytics.fact_settlement_line l JOIN analytics.recon_line rl USING (line_id) GROUP BY ROLLUP (l.currency, rl.line_class) ORDER BY 1 NULLS LAST, 2 NULLS LAST;
