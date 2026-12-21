# Report pages (wireframes in words) - build these, then add your real screenshots

Global: title bar "FinSight - SYNTHETIC DATA"; slicers on every page: Currency (single select, default INR), Processor, Date range (business date). Footer: "Reconciliation as-of 2026-12-03 (snapshot)".

1. **Financial Overview** - cards: Captured Due, Settled Gross, Variance, Recon Rate, Open Exceptions. Waterfall (Captured Due -> Missing -> Partial Shortfall -> Over Settled -> Tolerance/Other -> Settled Gross). Line: Variance by month. Table: variance by processor. Tooltip page: definition of Variance.
2. **Payment Performance** - Success Rate by method and month (line), Captured by method (stacked column), rolling 7-day captured, failure reasons (bar, filtered to FAILED). Drill: method -> failure_reason.
3. **Settlement & Reconciliation** - Matrix: classification x processor (count and amount). Bank reconciliation: batches by classification, difference. Pending Amount card. Time-to-settle (median/p95 from the SQL export if you add it as a table).
4. **Exception Investigation** - table of fact_exception (exception_id, type, entity_id, currency, impact_amount, age_days, aging_bucket, severity, reason_code) sorted by absolute impact; slicers Exception type, Severity, Aging bucket. **Drillthrough** page for one exception: shows the transaction (fact_payment), its settlement lines (fact_settlement_line filtered with TREATAS on txn_id), refunds. Export data enabled for the table.
5. **Merchant / Processor & Data Quality** - merchant ranking by unresolved variance (Top N, min. 100 due transactions), fee variance by processor x method, dispute rate (disputes / successful) by method, quarantine reasons table (import `reports/outputs/q17_data_quality_summary.csv` or `demo_snapshot/data_quality.csv`).

Interaction rules: cross-filter on; no bi-directional relationships; every visual shows currency in its axis title; empty selection shows the "No data" card (add a measure `IF ( COUNTROWS(fact_payment)=0, "No data for this selection" )`).
Accessibility: colour-blind safe palette, not colour alone for status (add text labels), min font 10 pt.
