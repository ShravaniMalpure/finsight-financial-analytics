# Business brief: where does settlement money go missing? (SYNTHETIC DATA)

**Audience:** a finance-operations lead at a *fictional* payment processor's merchant-services team. **Data:** 138,525 valid synthetic transactions (1 Sep 2025 to 30 Nov 2026), reconciliation as-of 3 Dec 2026, run `python -m finsight all`. All numbers below are read from `reports/outputs/*.csv` produced by the SQL in `sql/questions/`. Because the data is synthetic and the problems were injected by the generator, these are demonstrations of the method, **not** findings about any real processor, bank or merchant.

## Questions
1. How much captured money is not matched to settlement, and how is it split by cause? (q03, q11)
2. Which exception types are largest and how old are they? (q05)
3. Are fees in line with the agreements? (q08)
4. How long does settlement take, and is any processor slower? (q09)
5. Does the bank ledger agree with the settlement files? (q15)

## Findings
| # | Finding | Evidence (query -> value / denominator) |
|---|---|---|
| 1 | INR reconciliation rate is **94.43%** by count (107,241 of 113,562 due settleable transactions are matched). By processor 94.29% to 94.58% - no processor stands out. | q11, denominator = due settleable txns (expected date < as-of); LATE counts as not matched |
| 2 | Of the unreconciled INR value, **missing settlement is the largest component: INR 3,198,753.71 (0.82% of INR 392,122,882.79 due)**; partial settlements add INR 682,412.70; over-settlement offsets INR 5,725.00. | q03 sums over processors, INR |
| 3 | **4,391 INR transactions (3.87% of due) settled late**, with correct amounts and fees. If lateness is treated as a cost (cash delayed), it dominates by count, not by value. | q03 LATE_SETTLEMENT / q11 due_txns |
| 4 | Duplicate settlement lines: 198 INR transactions carry an identical line twice, worth INR 702,654.50 gross if paid twice. Our allocation counts them once and flags them; the bank batch totals still include them, which is why a human must decide. | q18 DUPLICATE_EXTRA, q03 |
| 5 | Fee mismatches are rare (0.19% to 0.41% of settled transactions per processor x method) and small in value in total (INR 4,664.44 absolute impact on 312 aged items in the largest bucket; see q08 for each method). | q08 mismatch_rate_pct |
| 6 | Median time to settle is 2 days (P01, P03) and 3 days (P02, a T+2 processor); p95 is 4, 5 and 4 days. | q09 |
| 7 | Bank side: 4 INR and 4 USD batches have no bank credit (INR 2,706,911.81 and USD 880.05 batch net); 4 INR and 4 USD credits differ from batch net (INR -1,100.00, USD -790.00); 12 bank credits match no batch. | q15, exception queue |
| 8 | UPI failure rate on Saturday/Sunday is ~12% vs ~8% on weekdays. This is an **injected pattern** in the generator, shown only to prove the analysis can surface it. | `analytics.fact_payment` (UPI attempts by weekday) |

## Recommendations (conditional on this being real data)
- Put the 202 HIGH-severity INR missing-settlement items and the 4 missing-credit INR batches at the top of a daily review queue; they carry the largest impact (q05 ranks them first and second).
- Add a rule to block double payment of identical lines before the file is released to the bank, because duplicates are paid through to the bank total.
- Track LATE separately from MISSING: a 1 to 5 business-day delay and a never-arrives item need different owners.
- Review the 31+ day bucket weekly: nothing in the synthetic data ever closes, so ageing is overstated (see caveats).

## Caveats and uncertainty
- Synthetic data with injected faults: rates and amounts reflect generator settings (e.g. ~0.8% missing, ~3% late), not the real world. The generator summary (`data/standard/GENERATION_SUMMARY.txt`) lists what was injected; the detection table in README shows what the SQL recovered.
- "Missing" at the as-of date also contains late items whose settlement would arrive after the extract; 37 of the 994 missing items have an expected date within the last 6 days of the extract.
- No resolution workflow exists, so aging is a snapshot of everything ever unresolved.
- Tolerance (0.05) and the "due = expected date < as-of" convention change classifications; they are documented policy choices.
- Correlation is not cause: nothing here explains *why* an item is missing.

## Follow-up questions
Do missing items cluster by merchant or day (q13, q16 are starting points)? What share of late items arrive within the processor's contractual window? Would a different tolerance change the match rate materially (rerun with `analytics.run_reconciliation(as_of, tol, fee_tol)`)?
