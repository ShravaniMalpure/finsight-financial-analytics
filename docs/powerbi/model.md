# Power BI model (spec - the .pbix is built by you; see setup_guide.md)

Source: `powerbi_export/*.csv` (built by `python -m finsight snapshot`; typed CSV, SYNTHETIC data). Label every page "Synthetic data".

## Tables and grain
| Table | Grain | Key | Notes |
|---|---|---|---|
| dim_date | day | date_key | mark as Date table; `is_business_day` column |
| dim_processor | processor | processor_id | |
| dim_method | method | method | |
| dim_status | status | status | `is_settleable`, sort_order |
| dim_merchant | merchant | merchant_id | currency of the merchant |
| fact_payment | one transaction | txn_id | includes the reconciliation columns (`classification`, `n_lines`, `gross_allocated`, `variance_amount`, `is_due`, ...) |
| fact_settlement_line | one settlement line | line_id | `line_class`: ALLOCATED, DUPLICATE_EXTRA, ORPHAN_LINE, REFUND_LINE |
| fact_refund | one refund | refund_id | |
| fact_settlement_batch | one batch | batch_id | bank reconciliation columns |
| fact_exception | one open exception | exception_id | review queue |

## Relationships (all one-to-many, single direction from dimension to fact)
- dim_date[date_key] 1:* fact_payment[business_date] (active); dim_date[date_key] 1:* fact_payment[expected_settlement_date] (inactive, use USERELATIONSHIP); dim_date 1:* fact_exception[due_date]
- dim_processor 1:* fact_payment[processor_id], fact_settlement_batch[processor_id], fact_exception[processor_id]
- dim_method 1:* fact_payment[method]; dim_status 1:* fact_payment[status]; dim_merchant 1:* fact_payment[merchant_id]
- fact_payment[txn_id] 1:* fact_refund[txn_id]
- fact_settlement_line[txn_id] is **not** related (orphan lines have no payment). Use `fact_settlement_line[line_class]` and its own slicers; drillthrough uses a measure with TREATAS (see measures.dax).

## Rules
- Add a **Currency** slicer (single select, default INR) on every page. Never sum INR and USD: every currency-sensitive measure below returns BLANK() if both currencies are selected.
- Column data types: amounts = Fixed decimal number; dates = Date; booleans = True/False.
- Do not enable bi-directional filtering. No row-level security is needed (no PII).
