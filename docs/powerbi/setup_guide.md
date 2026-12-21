# Power BI setup guide (manual steps are marked MANUAL; Claude cannot create or publish a .pbix)

Prerequisite: Power BI Desktop (Windows). No Power BI Service account is needed for anything in this repo.

1. Build the export: `python -m finsight snapshot` creates `powerbi_export/*.csv` (about 32 MB; git-ignored).  
2. MANUAL: Power BI Desktop -> Get data -> Text/CSV -> import every file in `powerbi_export/` (use "Transform data" and confirm types: amounts as Fixed decimal number, dates as Date, `is_due`/`is_business_day` as True/False).
3. MANUAL: Model view -> create the relationships listed in `model.md`; mark `dim_date` as date table; make the second date relationship inactive.
4. MANUAL: New table `_Measures` (Enter data, blank) and paste `measures.dax`.
5. MANUAL: Build the five pages from `wireframes.md`.
6. MANUAL **validate totals** against SQL before trusting any visual: with Currency = INR and all processors, `Due Txns` must equal the sum of `due_txns` for INR in `reports/outputs/q11_reconciliation_rate.csv`; `Variance` must equal captured - settled gross in q01 summed; `Open Exceptions` must equal the row count of `demo_snapshot/exceptions.csv` for INR. Record any difference.
7. MANUAL: save as `FinSight.pbix` (git-ignored by default; do not commit it if it embeds the data) and export page screenshots to `docs/screenshots/` (replace the "pending" slots in README.md only with real screenshots).
