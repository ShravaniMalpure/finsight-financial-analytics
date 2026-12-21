# FinSight: Payment Settlement Reconciliation Analytics (SQL + Python + Power BI)

**Reconciles payments, settlement files, refunds and bank credits for a payment processor, classifies every mismatch with a reason code, and ranks unresolved items for finance review. All data is synthetic.**

> **All data in this repository is synthetic.** The processors, merchants, transactions, settlement files and bank entries are fictional and generated with a fixed seed (20261221). Nothing here is a real payment gateway, a fraud-prevention system or a statement about any real bank loss.

![Reconciliation outcomes](docs/images/reconciliation_outcomes.png)

## Business problem
A payment processor settles money to merchants in batches. Finance operations must confirm that every successful payment was settled once, for the right amount, with the right fee, on time, and that the bank received what the settlement files say. FinSight reconciles four sources (transactions, settlement lines, refunds, bank ledger), labels each mismatch, and gives an investigation queue.

## Tech stack
PostgreSQL 16 (raw, quarantine and analytics layers, SQL functions), Python 3.11 to 3.13 (pandas, psycopg), Streamlit demo, matplotlib, pytest, ruff, Docker Compose, GitHub Actions workflow, Power BI (model, DAX, wireframes; you build the `.pbix`).

## What it does
- Generates seeded raw files with injected faults (duplicates, partial and missing settlements, fee over-charges, orphan lines, bad rows).
- Loads raw to staging to analytics; invalid rows go to quarantine with a reason; loads are idempotent with a SHA-256 load log.
- Runs `analytics.run_reconciliation` (as-of date, amount and fee tolerances, business-day calendar) and classifies every payment.
- Answers 18 SQL questions (daily bridge, method trends, gap summary, aging, fee check, time to settle, reconciliation rate, bank reconciliation, anomaly flags, data quality, money conservation) into `reports/outputs/`.
- Serves a 5-page Streamlit demo over a static snapshot, and exports a star schema for Power BI.

```mermaid
flowchart LR
  G[generate.py<br/>seeded synthetic CSVs] --> R[(raw.* text copies<br/>SHA-256 load log)]
  R --> Q[quarantine.rejected_record]
  R --> A[(analytics: dims + facts)]
  A --> M[run_reconciliation as-of, tolerances]
  M --> X[recon_txn / line / refund / batch / bank<br/>+ exception queue]
  X --> S[18 SQL questions -> reports/outputs]
  X --> D[demo_snapshot CSV] --> ST[Streamlit demo]
  X --> P[powerbi_export CSV] --> PB[Power BI model - you build the .pbix]
```
ERD (simplified): `dim_processor 1-* dim_merchant 1-* fact_payment 1-* fact_refund`; `fact_payment 1-* fact_settlement_line *-1 settlement_batch 1-1 fact_bank_ledger (via bank_reference)`; `dim_date`, `dim_method`, `dim_status`, `fee_rule` attach to `fact_payment`. Settlement lines carry no foreign key to payments, so orphan lines stay storable. Details: `docs/data_dictionary.md`, rules: `docs/policy_assumptions.md`.

## Sample output (real numbers from `demo_snapshot/` and `reports/outputs/`, as of 2026-12-03)
### Reconciliation rate
Headline KPI: matched (exact + within tolerance) divided by due, settleable transactions, per currency.

![Reconciliation rate by processor](docs/images/recon_rate_by_processor.png)

| Processor | Currency | Due txns | Matched txns | Rate (count) | Rate (value) |
|---|---|---:|---:|---:|---:|
| P01 | INR | 37,674 | 35,563 | 94.40% | 94.43% |
| P02 | INR | 33,689 | 31,767 | 94.29% | 94.47% |
| P03 | INR | 42,199 | 39,911 | 94.58% | 94.48% |
| P01 | USD | 1,249 | 1,193 | 95.52% | 94.83% |
| P02 | USD | 3,890 | 3,717 | 95.55% | 95.78% |
| P03 | USD | 4,708 | 4,491 | 95.39% | 94.49% |

### Exception queue
6,923 exception items in the queue (6,461 INR, 461 USD):

| Exception type | Items |
|---|---:|
| LATE_SETTLEMENT | 4,688 |
| UNMATCHED_MISSING | 994 |
| FEE_MISMATCH | 372 |
| PARTIAL_SETTLEMENT | 354 |
| DUPLICATE_LINE | 229 |
| OVER_SETTLED | 130 |
| ORPHAN_LINE | 87 |
| REFUND_NOT_DEDUCTED | 40 |
| UNEXPECTED_BANK_ENTRY / BANK_MISSING / BANK_AMOUNT_MISMATCH | 12 / 8 / 8 |

![Daily settlement variance, INR](docs/images/daily_variance_inr.png)
![Payment success rate by method](docs/images/method_success_rate.png)

### Sample data preview
First rows of `powerbi_export/fact_payment.csv` (generated, synthetic):

| txn_id | merchant_id | processor_id | method | currency | amount | business_date | status | classification | variance_amount |
|---|---|---|---|---|---:|---|---|---|---:|
| TXN00000001 | M0043 | P01 | UPI | INR | 3,229.32 | 2025-09-01 | SUCCESS | MATCHED_EXACT | 0.00 |
| TXN00000002 | M0057 | P03 | CARD | USD | 50.08 | 2025-09-01 | SUCCESS | MATCHED_EXACT | 0.00 |
| TXN00000003 | M0051 | P03 | NETBANKING | INR | 497.23 | 2025-09-01 | SUCCESS | MATCHED_EXACT | 0.00 |
| TXN00000004 | M0009 | P03 | UPI | INR | 4,340.64 | 2025-09-01 | SUCCESS | MATCHED_EXACT | 0.00 |

Merchants with the largest unresolved variance (`demo_snapshot/merchant_rank.csv`): Synthetic Merchant 009 (404 exception txns of 6,993 due, 5.78%, INR 390,635), 050 (6.07%, INR 237,224), 016 (6.03%, INR 192,477).

## Injected vs recovered (the check that the reconciliation works)
Generator summary vs what the SQL classified:

| Injected issue | Injected | Recovered | Note |
|---|---|---|---|
| Duplicate settlement lines | 229 | 229 DUPLICATE_LINE | exact |
| Over-settlement | 130 | 130 OVER_SETTLED | exact |
| Partial settlement | 355 | 354 PARTIAL_SETTLEMENT | one is a split whose other part arrived after the extract or is hidden by an earlier rule |
| Missing settlement | 975 | 994 UNMATCHED_MISSING | extra items are late lines pushed past the extract date |
| Fee over-charge | 374 | 372 FEE_MISMATCH | a few hidden under higher-priority classes |
| Sub-tolerance rounding | 574 | 563 MATCHED_WITHIN_TOLERANCE | rest sit under higher-priority classes |
| Orphan settlement lines | 40 | 87 ORPHAN_LINE | 40 injected plus lines of quarantined conflicting-duplicate transactions |
| Source duplicates / bad rows | 259 exact, 53 conflicting IDs, 25 invalid | 259 de-duplicated, 106 rows quarantined (53 IDs), 25 quarantined | exact |

These results reflect the fault rates set in the generator; they show the method recovers planted faults, not how a real processor behaves. Findings memo with denominators: `docs/business_brief.md`.

## Quick start
Needs Python 3.11 to 3.13 and PostgreSQL 16 (local install, or `docker compose up -d db`).
```bash
# macOS / Linux
python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
cp .env.example .env              # local demo credentials only
export DATABASE_URL=postgresql://analyst:analyst@localhost:5432/finsight   # createdb finsight first
python -m finsight all            # generate -> load -> questions -> snapshot -> benchmark
python -m pytest -q
streamlit run app/streamlit_app.py
```
```powershell
# Windows PowerShell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql://analyst:analyst@localhost:5432/finsight"
python -m finsight all; python -m pytest -q; streamlit run app/streamlit_app.py
```
Individual steps: `python -m finsight generate|load|questions|snapshot|benchmark [--data data/standard --scale 1 --as-of 2026-12-03]`. Regenerate the README charts with `python scripts/make_readme_images.py`.

## Dashboard and Power BI
- Streamlit demo (`app/streamlit_app.py`): Financial Overview, Payment Performance, Settlement & Reconciliation, Exception Investigation, Merchant/Processor & Data Quality; currency, processor and as-of filters, variance bridge, drill-through, CSV export, KPI definitions, freshness note. It reads a static snapshot.
- Power BI: model, about 18 DAX measures, wireframes and setup steps are in `docs/powerbi/`. The `.pbix` is not built, so no Power BI screenshots exist. The charts in this README come from `scripts/make_readme_images.py` and the snapshot CSVs.

## Tests and verification (build environment: Linux, PostgreSQL 16.15, Python 3.13.18)
- `python -m finsight all` from an empty database succeeded; `python -m pytest -q`: **45 passed**; `ruff check .` clean; `pip check` clean.
- Standard dataset: 138,915 raw transactions (2025-09-01 to 2026-11-30; 138,525 valid after quarantine), 128,845 settlement lines, 5,132 refunds, 234 disputes, 1,901 bank entries.
- Tests cover a hand-calculated 21-transaction fixture (`docs/fixture_walkthrough.md`: exact, tolerance, split, partial, missing, late, fee mismatch, duplicate, refund, orphan, currency separation, business-day lag, IST rollover, as-of boundaries), money-conservation identities, idempotency, SQL-vs-Python calendar parity, constraints, generator determinism, dashboard smoke test and DAX-mirror parity.
- Benchmarks (`docs/benchmark.md`, one shared 4-core machine): an index on `fact_settlement_line(txn_id)` took the drill-through lookup from about 10 ms to 0.13 ms; a 3x dataset (416,547 transactions) was also run. Run-to-run noise is up to about 2x; no enterprise-scale claim.

## Limitations and what is not verified
- Synthetic data; injected fault rates set the results. The business-day calendar uses illustrative holidays. Aging is overstated because nothing is ever resolved. Rule-based anomaly flags are not fraud findings.
- **Not verified:** Docker Compose (never executed), GitHub Actions (never run), any hosted deployment, a real browser session (the app was tested with Streamlit's AppTest), Power BI.
- The standard dataset is generated on demand into `data/` (git-ignored, about 20 MB), not committed.

## License
No license chosen yet; see `LICENSE_NOTE.md`. Release checklist: tests green, regenerate snapshot, choose license, check `git status` for large files and secrets, publish with your own GitHub account.
