# Fixture walkthrough (hand-calculated expectations)

`tests/fixtures/` is a 21-transaction dataset, as-of **2026-01-16**, designed so every rule can be checked by hand. `tests/test_hand_calculated.py` asserts the values below; none were copied from program output.

| Txn | Situation | Expected result and the arithmetic |
|---|---|---|
| T01 | exact settlement (also appears twice in the source) | MATCHED_EXACT; fee 2% x 1000 = 20.00; one copy de-duplicated |
| T02, T18 | UPI exact | MATCHED_EXACT; T18 also has refund R02 |
| T03 | 1999.99 settled vs 2000.00 | MATCHED_WITHIN_TOLERANCE (diff 0.01 <= 0.05), variance 0.01 |
| T04 | split into 1800 + 1200 in one batch | MATCHED_EXACT, 2 lines, allocated 3000.00, fee 60.00 |
| T05 | 2500 of 4000 settled | PARTIAL_SETTLEMENT, variance 1500.00 |
| T06 | no line, expected 7 Jan | UNMATCHED_MISSING, variance 800.00 |
| T07 | settled Fri 9 Jan, expected Wed 7 Jan | LATE_SETTLEMENT, 2 business days late |
| T08 | fee 45.00 charged, agreement says 2% x 1500 = 30.00 | FEE_MISMATCH, fee variance 15.00 |
| T09 | identical line twice | DUPLICATE_LINE; allocated once (700.00), excess 700.00 flagged |
| T10 / T11 | FAILED / PENDING | NOT_SETTLEABLE |
| T12 | P02 (T+2), Fri 9 Jan | expected Tue 13 Jan; fee 1% x 1000 + 1.00 = 11.00; MATCHED_EXACT |
| T13 | P02, Sat 10 Jan, holiday Wed 14 Jan | Sat rolls to Mon 12, +2 business days skipping the holiday = Thu 15 Jan; MATCHED_EXACT |
| T14 / T15 | USD 100 vs INR 100 | separate currency totals (INR 17,450.00 due, USD 100.00 due) |
| T16 | expected 16 Jan = as-of | NOT_YET_DUE (due is strictly before as-of) |
| T17 | REFUNDED, refund line -1200 | MATCHED_EXACT, refund R01 REFUND_MATCHED |
| T21 | created 20:30 UTC 5 Jan = 02:00 IST 6 Jan | business date 6 Jan, expected 7 Jan; MATCHED_EXACT |
| T19, T20 | conflicting duplicate IDs (400 vs 410), negative amount | quarantined; line L04 (for T19) becomes ORPHAN_LINE (TXN_QUARANTINED) |
| L09 | line for TXNX0001 which is not in the source | ORPHAN_LINE (TXN_NOT_IN_SOURCE) |

**Bridge (INR, due):** captured 17,450.00 - settled gross 15,149.99 = variance 2,300.01 = 800.00 + 1,500.00 + 0.01.
**Lines:** 20 lines in total; INR net 15,008.24 = allocated 14,861.99 + duplicate 700.00 + orphans 646.25 - refund line 1,200.00 (class totals partition the file total).
**Bank:** batch B net 7,816.24 vs credit 7,750.00 = -66.24 (BANK_AMOUNT_MISMATCH); batch D has no credit (BANK_MISSING); credit B8 777.00 has no batch (UNEXPECTED_BANK_ENTRY); batch C credited one business day late (informational).
**Queue:** 11 exceptions, none auto-resolved. Reconciliation rate: 11 matched / 16 due.
