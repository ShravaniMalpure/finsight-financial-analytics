# 90-second demo script and interview questions (all grounded in this repo)

## 90-second demo
1. (10 s) "FinSight is a reconciliation workbench for a *fictional* payment processor, on synthetic data: 138k transactions, 129k settlement lines, a bank ledger."
2. (20 s) Financial Overview: "Captured-to-settled variance bridge; INR reconciliation rate 94.43% with a stated denominator: due settleable transactions."
3. (20 s) Exception Investigation: filter to HIGH, aging 31+, drill into one missing settlement: transaction, its lines, bank batch.
4. (20 s) Tests: "A 21-transaction fixture with hand-calculated answers covers splits, duplicates, holidays, IST date rollover and quarantine. `pytest`: all green."
5. (20 s) Design: "Classes are mutually exclusive, ambiguous items are never auto-matched, and re-running changes nothing (idempotency test with table hashes)."

## 10 interview questions
1. **Why `NUMERIC` and not float?** Money must add exactly; tests assert `captured - settled = variance` to the paisa.
2. **How do you handle 1:N settlement lines?** Aggregate lines per transaction first (CTE-style subquery), never join lines to payments row by row; duplicate identical lines are counted once and flagged.
3. **How do you stop double counting duplicates?** `row_number()` over (txn, batch, type, gross, fee); rank > 1 is DUPLICATE_EXTRA and excluded from allocation.
4. **Why is "due" strictly before the as-of date?** The as-of day's file is incomplete; this avoids false "missing" alarms. It is documented policy and tested at the boundary (T16, and the as-of 7 Jan run).
5. **How do you ensure classes are mutually exclusive?** One CASE with ordered rules, primary key on `recon_txn`, and tests that class counts add to transactions and class variances add to the bridge.
6. **How is the business-day lag computed?** `dim_date.bd_seq`/`next_bd_seq`; SQL function result is compared to a Python implementation for 60 days x 4 lags.
7. **What is idempotency here?** Raw loads are keyed by file SHA-256; derived tables are rebuilt in one transaction; a test compares md5 hashes of every output table before and after a second run.
8. **Why quarantine instead of fixing bad rows?** Conflicting duplicate IDs cannot be resolved without a source of truth; rows are kept with a reason and affected settlement lines surface as orphans.
9. **What would you not claim from this project?** Real-world loss rates, fraud detection, enterprise scale, or any impact: the data is synthetic and injected issues set the rates.
10. **How did the index help, and how do you know?** `ix_fsl_txn` took one-transaction line lookups from 10.13 ms to 0.13 ms median (an earlier run: 8.49 to 0.12) (EXPLAIN ANALYZE in `reports/benchmark/`), on one machine.

## Resume bullets (use ONLY once you have run it yourself and, for the dashboard line, built the Power BI report)
- Built a PostgreSQL payment-reconciliation pipeline on 138k synthetic transactions: deterministic matching, 11 mutually exclusive classifications, quarantine layer, exception queue; 45 automated tests including hand-calculated fixtures.
- Wrote 18 analytical SQL queries (windows, percentiles, bridges) and measured an index that cut a drill-through query from about 10 ms to 0.13 ms (single machine).
- Delivered a Streamlit demo and a Power BI model/DAX specification (the .pbix is yours to complete).

LinkedIn one-liner (conditional on the above): "Payment reconciliation analytics project on synthetic data: PostgreSQL, SQL, Python, Streamlit, Power BI model."
