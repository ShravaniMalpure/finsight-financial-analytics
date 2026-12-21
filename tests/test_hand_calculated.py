"""Every expected value below was calculated by hand from tests/fixtures (see docs/fixture_walkthrough.md), not copied from program output."""
from decimal import Decimal as D

CLASSES = {
    "MATCHED_EXACT": ["T01", "T02", "T04", "T12", "T13", "T14", "T15", "T17", "T18", "T21"],   # T04 = 2-line split, T13 = holiday-aware, T21 = IST date rollover
    "MATCHED_WITHIN_TOLERANCE": ["T03"],     # 1999.99 vs 2000.00
    "PARTIAL_SETTLEMENT": ["T05"],           # 2500 of 4000
    "UNMATCHED_MISSING": ["T06"],
    "LATE_SETTLEMENT": ["T07"],              # settled 2 business days late
    "FEE_MISMATCH": ["T08"],                 # 45 charged vs 30 agreed
    "DUPLICATE_LINE": ["T09"],
    "NOT_SETTLEABLE": ["T10", "T11"],
    "NOT_YET_DUE": ["T16"],                  # expected 2026-01-16 == as-of, boundary is exclusive
}


def test_classification_of_every_transaction(q):
    got = {t: c for t, c in q("SELECT txn_id, classification FROM analytics.recon_txn")}
    want = {t: c for c, ts in CLASSES.items() for t in ts}
    assert got == want


def test_classes_are_mutually_exclusive_and_exhaustive(q):
    n_txn, n_rows, n_distinct = q("SELECT (SELECT count(*) FROM analytics.fact_payment), count(*), count(DISTINCT txn_id) FROM analytics.recon_txn")[0]
    assert n_txn == n_rows == n_distinct == 19 == sum(len(v) for v in CLASSES.values())


def test_expected_settlement_dates_incl_weekend_holiday_and_ist_rollover(q):
    d = dict(q("SELECT txn_id, expected_settlement_date::text FROM analytics.fact_payment"))
    assert d["T01"] == "2026-01-06"
    assert d["T12"] == "2026-01-13"   # Fri +2bd (P02) -> Tue
    assert d["T13"] == "2026-01-15"   # Sat -> Mon, +2bd skipping holiday Wed 14th -> Thu
    assert d["T21"] == "2026-01-07"   # created 20:30 UTC Jan 5 = Jan 6 02:00 IST -> business date Jan 6 -> +1bd
    assert q("SELECT business_date::text FROM analytics.fact_payment WHERE txn_id='T21'")[0][0] == "2026-01-06"


def test_expected_fees_from_effective_dated_rules(q):
    f = dict(q("SELECT txn_id, expected_fee FROM analytics.fact_payment"))
    assert f["T01"] == D("20.00") and f["T08"] == D("30.00") and f["T12"] == D("11.00") and f["T13"] == D("6.00") and f["T14"] == D("3.30") and f["T02"] == D("0.00")


def test_split_lines_are_aggregated_without_double_counting(q):
    assert q("SELECT n_lines, gross_allocated, fee_allocated FROM analytics.recon_txn WHERE txn_id='T04'") == [(2, D("3000.00"), D("60.00"))]


def test_duplicate_line_not_double_counted_but_flagged(q):
    assert q("SELECT n_lines, n_duplicate_lines, gross_allocated FROM analytics.recon_txn WHERE txn_id='T09'") == [(2, 1, D("700.00"))]
    assert q("SELECT impact_amount FROM analytics.exception WHERE exception_id='EXC-TXN-T09'") == [(D("700.00"),)]


def test_partial_missing_and_fee_variances(q):
    v = dict(q("SELECT txn_id, variance_amount FROM analytics.recon_txn WHERE txn_id IN ('T03','T05','T06','T07','T16')"))
    assert v == {"T03": D("0.01"), "T05": D("1500.00"), "T06": D("800.00"), "T07": D("0.00"), "T16": D("0.00")}
    assert q("SELECT fee_variance FROM analytics.recon_txn WHERE txn_id='T08'") == [(D("15.00"),)]


def test_business_day_lag_of_late_settlement(q):
    assert q("SELECT late_bd FROM analytics.recon_txn WHERE txn_id='T07'") == [(2,)]


def test_currency_separation(q):
    rows = q("SELECT p.currency, sum(p.amount) FILTER (WHERE t.is_due) FROM analytics.recon_txn t JOIN analytics.fact_payment p USING (txn_id) GROUP BY 1 ORDER BY 1")
    assert rows == [("INR", D("17450.00")), ("USD", D("100.00"))]


def test_money_bridge_conserves_for_inr(q):
    cap, settled, var = q("""SELECT sum(p.amount), sum(t.gross_allocated), sum(t.variance_amount) FROM analytics.recon_txn t
                             JOIN analytics.fact_payment p USING (txn_id) WHERE t.is_due AND p.currency='INR'""")[0]
    assert (cap, settled, var) == (D("17450.00"), D("15149.99"), D("2300.01"))
    assert cap - settled == var
    comp = dict(q("SELECT classification, sum(variance_amount) FROM analytics.recon_txn t WHERE is_due AND variance_amount<>0 GROUP BY 1"))
    assert comp == {"MATCHED_WITHIN_TOLERANCE": D("0.01"), "PARTIAL_SETTLEMENT": D("1500.00"), "UNMATCHED_MISSING": D("800.00")}


def test_line_classes_add_up_to_file_total(q):
    by = {(c, k): (n, net) for c, k, n, net in q("SELECT l.currency, rl.line_class, count(*), sum(l.net_amount) FROM analytics.fact_settlement_line l JOIN analytics.recon_line rl USING (line_id) GROUP BY 1, 2")}
    assert by[("INR", "ALLOCATED")] == (15, D("14861.99"))
    total = q("SELECT sum(net_amount) FROM analytics.fact_settlement_line WHERE currency='INR'")[0][0]
    assert total == D("15008.24")
    assert sum(v[1] for k, v in by.items() if k[0] == "INR") == total   # classes partition the lines
    assert by[("INR", "DUPLICATE_EXTRA")] == (1, D("700.00"))
    assert by[("INR", "ORPHAN_LINE")] == (2, D("646.25"))
    assert by[("INR", "REFUND_LINE")] == (1, D("-1200.00"))
    assert q("SELECT count(*) FROM analytics.fact_settlement_line")[0][0] == 20


def test_orphan_reasons(q):
    assert dict(q("SELECT line_id, reason_code FROM analytics.recon_line WHERE line_class='ORPHAN_LINE'")) == {"L04": "TXN_QUARANTINED", "L09": "TXN_NOT_IN_SOURCE"}


def test_refund_reconciliation(q):
    assert dict(q("SELECT refund_id, classification FROM analytics.recon_refund")) == {"R01": "REFUND_MATCHED", "R02": "REFUND_NOT_DEDUCTED"}


def test_bank_reconciliation(q):
    c = dict(q("SELECT batch_id, classification FROM analytics.recon_batch"))
    assert c == {"BAT-A": "BANK_MATCHED", "BAT-B": "BANK_AMOUNT_MISMATCH", "BAT-C": "BANK_MATCHED", "BAT-D": "BANK_MISSING",
                 "BAT-E": "BANK_MATCHED", "BAT-F": "BANK_MATCHED", "BAT-G": "BANK_MATCHED", "BAT-H": "BANK_MATCHED"}
    assert q("SELECT batch_net, bank_amount, difference FROM analytics.recon_batch WHERE batch_id='BAT-B'") == [(D("7816.24"), D("7750.00"), D("-66.24"))]
    assert q("SELECT bank_lag_bd FROM analytics.recon_batch WHERE batch_id='BAT-C'") == [(1,)]
    assert q("SELECT entry_id FROM analytics.recon_bank_entry WHERE classification='UNEXPECTED_BANK_ENTRY'") == [("B8",)]


def test_exception_queue_keeps_every_unresolved_item_visible(q):
    types = dict(q("SELECT exception_type, count(*) FROM analytics.exception GROUP BY 1"))
    assert types == {"PARTIAL_SETTLEMENT": 1, "UNMATCHED_MISSING": 1, "LATE_SETTLEMENT": 1, "FEE_MISMATCH": 1, "DUPLICATE_LINE": 1, "ORPHAN_LINE": 2,
                     "REFUND_NOT_DEDUCTED": 1, "BANK_AMOUNT_MISMATCH": 1, "BANK_MISSING": 1, "UNEXPECTED_BANK_ENTRY": 1}
    assert q("SELECT count(*) FROM analytics.exception WHERE queue_status NOT IN ('NEEDS_REVIEW','MONITOR')")[0][0] == 0
    imp = dict(q("SELECT exception_id, impact_amount FROM analytics.exception"))
    assert imp["EXC-TXN-T05"] == D("1500.00") and imp["EXC-TXN-T06"] == D("800.00") and imp["EXC-TXN-T08"] == D("15.00")
    assert imp["EXC-RFD-R02"] == D("100.00") and imp["EXC-BAT-BAT-B"] == D("-66.24") and imp["EXC-BNK-B8"] == D("777.00")


def test_aging_buckets_as_of(q):
    a = {e: (age, b) for e, age, b in q("SELECT exception_id, age_days, aging_bucket FROM analytics.exception WHERE entity_kind='TRANSACTION'")}
    assert a["EXC-TXN-T05"] == (9, "8-14 days") and a["EXC-TXN-T08"] == (8, "8-14 days")


def test_reconciliation_rate_denominator(q):
    due, matched = q("SELECT count(*), count(*) FILTER (WHERE classification IN ('MATCHED_EXACT','MATCHED_WITHIN_TOLERANCE')) FROM analytics.recon_txn WHERE is_due")[0]
    assert (due, matched) == (16, 11)   # 19 valid txns - 2 not settleable (T10,T11) - 1 not yet due (T16)
