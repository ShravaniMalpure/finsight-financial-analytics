"""Quarantine, idempotency, schema constraints, calendar parity, as-of behaviour, question runner."""
from datetime import date, timedelta

import psycopg
import pytest

from finsight import db, load, questions
from finsight.calendar import BusinessCalendar
from tests.conftest import AS_OF, FIXTURE


def test_quarantine_reasons(q):
    got = sorted(q("SELECT source_key, reason_code, action FROM quarantine.rejected_record"))
    assert got == [("T01", "EXACT_DUPLICATE_ROW", "DEDUPED_KEPT_ONE"), ("T19", "CONFLICTING_DUPLICATE_ID", "QUARANTINED"),
                   ("T19", "CONFLICTING_DUPLICATE_ID", "QUARANTINED"), ("T20", "NON_POSITIVE_AMOUNT", "QUARANTINED")]
    assert q("SELECT count(*) FROM analytics.fact_payment WHERE txn_id IN ('T19','T20')")[0][0] == 0
    assert q("SELECT count(*) FROM raw.transactions")[0][0] == 23   # raw is immutable: nothing dropped


def _fingerprint(conn):
    parts = []
    for t, order in [("recon_txn", "txn_id"), ("recon_line", "line_id"), ("recon_refund", "refund_id"), ("recon_batch", "batch_id"),
                     ("recon_bank_entry", "entry_id"), ("exception", "exception_id")]:
        parts.append(conn.execute(f"SELECT md5(string_agg(x::text, '|' ORDER BY {order})) FROM analytics.{t} x").fetchone()[0])
    parts.append(conn.execute("SELECT md5(string_agg(x::text, '|' ORDER BY txn_id)) FROM analytics.fact_payment x").fetchone()[0])
    return parts


def test_repeated_processing_is_idempotent(test_url, loaded):
    with psycopg.connect(test_url) as c:
        before = _fingerprint(c)
        counts = c.execute("SELECT (SELECT count(*) FROM raw.transactions), (SELECT count(*) FROM raw.settlement_lines)").fetchone()
    again = load.load_and_build(test_url, FIXTURE, AS_OF)
    assert set(again["raw"].values()) == {"unchanged"} and again["migrations"] == []
    with psycopg.connect(test_url) as c:
        assert _fingerprint(c) == before
        assert c.execute("SELECT (SELECT count(*) FROM raw.transactions), (SELECT count(*) FROM raw.settlement_lines)").fetchone() == counts
        c.execute("SELECT analytics.run_reconciliation(%s)", (AS_OF,))   # re-running only the matching step is also stable
        assert _fingerprint(c) == before


def test_sql_calendar_matches_python_calendar(q):
    holidays = {date.fromisoformat(h) for (h,) in q("SELECT holiday_date::text FROM raw.holidays")}
    cal = BusinessCalendar(holidays)
    start = date(2026, 1, 1)
    for i in range(60):
        d = start + timedelta(days=i)
        for n in (0, 1, 2, 3):
            assert q("SELECT analytics.add_business_days(%s, %s)", (d, n))[0][0] == cal.add_business_days(d, n), (d, n)


def test_as_of_boundary_is_exclusive_and_unresolved_stay_visible(test_url, loaded):
    with psycopg.connect(test_url) as c:
        try:
            c.execute("SELECT analytics.run_reconciliation(%s)", (date(2026, 1, 7),))
            cls = dict(c.execute("SELECT txn_id, classification FROM analytics.recon_txn").fetchall())
            assert cls["T06"] == "NOT_YET_DUE"       # expected 2026-01-07 is not < as-of 2026-01-07
            assert cls["T05"] == "NOT_YET_DUE"       # partially settled but the window is still open
            assert "T16" not in cls and "T12" not in cls   # transactions after the as-of date are excluded
            c.execute("SELECT analytics.run_reconciliation(%s)", (date(2026, 1, 8),))
            assert dict(c.execute("SELECT txn_id, classification FROM analytics.recon_txn").fetchall())["T06"] == "UNMATCHED_MISSING"
        finally:
            c.rollback()


def test_tolerance_parameter_changes_classification(test_url, loaded):
    with psycopg.connect(test_url) as c:
        try:
            c.execute("SELECT analytics.run_reconciliation(%s, 0.00, 0.05)", (AS_OF,))
            assert c.execute("SELECT classification FROM analytics.recon_txn WHERE txn_id='T03'").fetchone()[0] == "PARTIAL_SETTLEMENT"
        finally:
            c.rollback()


def test_constraints_reject_bad_money(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO analytics.fact_settlement_line VALUES ('X','BAT-A','T01',NULL,'SALE',10,1,5,'2026-01-06','P01','INR')")
    conn.rollback()
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE analytics.fact_payment SET amount = -1 WHERE txn_id='T01'")
    conn.rollback()


def test_no_overlapping_fee_rules(q):
    assert q("""SELECT count(*) FROM analytics.fee_rule a JOIN analytics.fee_rule b ON a.fee_rule_id < b.fee_rule_id AND a.processor_id=b.processor_id
                AND a.method=b.method AND a.currency=b.currency AND a.effective_from <= b.effective_to AND b.effective_from <= a.effective_to""")[0][0] == 0


def test_all_questions_run_on_fixture(test_url, loaded, tmp_path):
    counts = questions.run_all(test_url, tmp_path)
    assert len(counts) == 18 and counts["q10_exception_investigation"] >= 2
    assert counts["q03_settlement_gap_summary"] > 0


def test_question_values_on_fixture(q):
    rate = q(open(db.ROOT / "sql/questions/q11_reconciliation_rate.sql").read())
    due = {(r[0], r[1]): (r[2], r[3]) for r in rate}
    # P01 INR due: T01,T02,T03,T04,T05,T06,T07,T08,T09,T15,T17,T18,T21 = 13; matched: T01,T02,T03,T04,T15,T17,T18,T21 = 8
    assert due[("P01", "INR")] == (13, 8) and due[("P01", "USD")] == (1, 1) and due[("P02", "INR")] == (2, 2)
    ttl = q(open(db.ROOT / "sql/questions/q09_time_to_settle.sql").read())
    assert ttl[0][0] == "P01"
