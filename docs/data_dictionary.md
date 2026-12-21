# Data dictionary and KPI dictionary

Layers: `raw.*` (all text, immutable copy of the CSV extracts) -> `quarantine.rejected_record` (rows rejected/de-duplicated, with reason) -> `analytics.*` (typed model).

## Grain of each table
| Table | One row per | Key |
|---|---|---|
| `analytics.fact_payment` | valid, de-duplicated transaction | txn_id |
| `analytics.fact_settlement_line` | settlement allocation line (a txn may have several; may repeat) | line_id (txn_id has no FK on purpose: orphans must be storable) |
| `analytics.settlement_batch` | processor x currency x settlement date file | batch_id, bank_reference unique |
| `analytics.fact_refund` | refund event | refund_id |
| `analytics.fact_dispute` | dispute | dispute_id |
| `analytics.fact_bank_ledger` | bank credit | entry_id |
| `analytics.recon_txn` | transaction (classification + allocated amounts) | txn_id |
| `analytics.recon_line` | settlement line (ALLOCATED / DUPLICATE_EXTRA / ORPHAN_LINE / REFUND_LINE) | line_id |
| `analytics.recon_refund`, `recon_batch`, `recon_bank_entry` | refund / batch / bank entry | id |
| `analytics.exception` | open review item | exception_id (deterministic: `EXC-<kind>-<id>`) |
| dims: `dim_date, dim_processor, dim_method, dim_status, dim_merchant, fee_rule` | | |

Money is `NUMERIC(14,2)`. Constraints: amount > 0, `net = gross - fee`, fee rule dates ordered; a test asserts fee rules never overlap.

## Quarantine reason codes
EXACT_DUPLICATE_ROW (kept one), CONFLICTING_DUPLICATE_ID, NON_POSITIVE_AMOUNT, BAD_AMOUNT, BAD_TIMESTAMP, UNKNOWN_CURRENCY, MISSING_MERCHANT, UNKNOWN_MERCHANT, UNKNOWN_METHOD, UNKNOWN_STATUS, CURRENCY_MERCHANT_MISMATCH, MISSING_TXN_ID, ORPHAN_REFUND, REFUND_EXCEEDS_TRANSACTION, CURRENCY_MISMATCH, NET_NOT_GROSS_MINUS_FEE.

## Reconciliation classes (transaction grain, mutually exclusive)
See `docs/policy_assumptions.md` (order of rules) and the header of `sql/transform/20_reconcile.sql`.

## KPI definitions
| KPI | Definition | Denominator / edge cases |
|---|---|---|
| Reconciliation rate (count) | MATCHED_EXACT + MATCHED_WITHIN_TOLERANCE / due settleable transactions | Excludes NOT_YET_DUE and non-settleable. LATE is not matched. Per currency. |
| Reconciliation rate (value) | same, by captured amount | |
| Captured (due) | sum(amount) of due settleable transactions | zero-amount rows are rejected at load |
| Variance | captured (due) - de-duplicated settled gross | = missing + partial shortfall - over-settled + tolerance diffs (tested) |
| Success rate | (SUCCESS + REFUNDED) / all attempts | PENDING counts as an attempt |
| Effective fee rate | actual fee / settled gross on allocated lines | transactions without lines excluded |
| Time to settle | calendar days from transaction business date to last settlement line | median and p95 via `percentile_cont`; only settled, correct-amount transactions |
| Pending balance | PENDING-status payments (+ settleable not yet due) | |
| Aging | as-of date - expected settlement date; buckets 0, 1-3, 4-7, 8-14, 15-30, 31+ days | a future-dated item has age <= 0 |
| Dispute rate | disputes / successful transactions | dispute data exists in this synthetic set; dispute money is not netted from settlement |
