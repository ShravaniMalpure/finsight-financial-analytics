# Policy assumptions (all synthetic; these are modelling choices, not facts about any bank)

| Topic | Assumption used in this project |
|---|---|
| Data | Fully synthetic (`python -m finsight generate`, seed 20261221). Fictional processors "Kestrel / Lotus / Harbor", merchants "Synthetic Merchant NNN". No card numbers, accounts or personal data exist anywhere. |
| Currency | INR for 55 merchants and USD (card only) for 5 international merchants. Every report groups by currency; currencies are never summed or converted. |
| Time zone | Timestamps are stored as UTC (`timestamptz`). The **business date** is the `Asia/Kolkata` calendar date (a payment at 20:30 UTC on 5 Jan belongs to 6 Jan). |
| Business days | Monday to Friday except the 10 *illustrative* holidays in `holidays.csv` (not an official bank-holiday list). |
| Settlement lag | Processor P01 and P03 settle T+1, P02 T+2 business days. A payment made on a non-business day is treated as made on the next business day before the lag is added. |
| Authoritative sources | Payment status: transaction extract. Settlement amount/fee/date: settlement lines. Cash received: bank ledger (matched to a batch by `bank_reference`). Fee agreement: `fee_rule` (effective-dated). |
| Settleable | Only SUCCESS and REFUNDED payments are expected to settle. FAILED, PENDING, REVERSED are not. |
| Due | A settleable payment is *due* when its expected settlement date is **strictly before** the as-of date (the as-of day's settlement file is treated as not yet complete). |
| Tolerance | Amount tolerance 0.05 (same currency unit), fee tolerance 0.05; both are parameters of `analytics.run_reconciliation`. |
| Matching | Deterministic only: `txn_id` (lines), `refund_id` (refund lines), `bank_reference` (batches), plus amount and currency. **No fuzzy matching.** Anything that does not match by rule stays visible in `analytics.exception` as NEEDS_REVIEW; nothing is auto-closed. |
| Duplicates | Source: identical rows are de-duplicated (logged); rows sharing an ID but differing in content are all quarantined (we cannot know which is right). Settlement: an identical line (same txn, batch, amount, fee) repeated is counted once for allocation and flagged DUPLICATE_LINE for a human. |
| Classification order | One class per transaction, first rule wins: NOT_SETTLEABLE / UNEXPECTED_SETTLEMENT, NOT_YET_DUE / UNMATCHED_MISSING, DUPLICATE_LINE, PARTIAL_SETTLEMENT, OVER_SETTLED, FEE_MISMATCH, LATE_SETTLEMENT, MATCHED_WITHIN_TOLERANCE, MATCHED_EXACT. A transaction with two problems shows the first; its second problem can still be seen in the numeric columns (`fee_variance`, `late_bd`). |
| Late | Last settlement line dated after the expected date. LATE is an open timing exception and is **not** counted in the reconciliation rate numerator. |
| Sign convention | Sale lines positive, refund lines negative (`gross_amount`); `net = gross - fee`. Variance = captured - de-duplicated settled gross (positive = money not received). |
| Refunds | A refund should appear as one REFUND line carrying the refund_id, dated at the refund's expected settlement date. Missing = REFUND_NOT_DEDUCTED. |
| Bank | Batch net (sum of line nets, including duplicates and orphan lines, because the bank pays what the file says) should equal one bank credit with the batch reference. |
| Anomaly flags | Transparent statistical rule (trailing 28-day mean + 3 sd of the daily gap ratio, needs 14 days). They indicate days to look at, **not** fraud or loss. |
| Scope | Not a payment gateway, not a fraud-prevention system, no credit scoring, no personal financial advice. Money amounts here are simulated and do not represent any real bank loss. |
