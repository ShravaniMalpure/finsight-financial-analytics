"""Checks on the standard dataset in the `finsight` database (python -m finsight all). Skipped when that database is not loaded."""

import psycopg
import pytest

from finsight import db
from finsight.generate import generate


@pytest.fixture(scope="module")
def std():
    try:
        c = psycopg.connect(db.url())
        n = c.execute("SELECT count(*) FROM analytics.fact_payment").fetchone()[0]
    except psycopg.Error:
        pytest.skip("standard dataset not loaded")
    if n < 100_000:
        pytest.skip("standard dataset not loaded at full size")
    yield c
    c.close()


def test_at_least_100k_primary_events(std):
    assert std.execute("SELECT count(*) FROM raw.transactions").fetchone()[0] >= 120_000


def test_month_span_and_statuses(std):
    lo, hi = std.execute("SELECT min(business_date), max(business_date) FROM analytics.fact_payment").fetchone()
    assert (hi - lo).days >= 12 * 30
    assert {r[0] for r in std.execute("SELECT DISTINCT status FROM analytics.fact_payment")} == {"SUCCESS", "PENDING", "FAILED", "REVERSED", "REFUNDED"}


def test_classes_partition_transactions(std):
    n, d = std.execute("SELECT count(*), count(DISTINCT txn_id) FROM analytics.recon_txn").fetchone()
    assert n == d == std.execute("SELECT count(*) FROM analytics.fact_payment").fetchone()[0]


def test_bridge_conserves_per_currency_and_class(std):
    for cur in ("INR", "USD"):
        cap, settled, var = std.execute("""SELECT sum(p.amount), sum(t.gross_allocated), sum(t.variance_amount) FROM analytics.recon_txn t
                                           JOIN analytics.fact_payment p USING (txn_id) WHERE t.is_due AND p.currency=%s""", (cur,)).fetchone()
        assert cap - settled == var
    total = std.execute("SELECT sum(net_amount) FROM analytics.fact_settlement_line").fetchone()[0]
    classified = std.execute("SELECT sum(l.net_amount) FROM analytics.fact_settlement_line l JOIN analytics.recon_line r USING (line_id)").fetchone()[0]
    assert total == classified   # every line has exactly one class, so class totals add to the file total


def test_every_injected_issue_type_is_found(std):
    got = {r[0] for r in std.execute("SELECT DISTINCT classification FROM analytics.recon_txn")}
    assert {"MATCHED_EXACT", "MATCHED_WITHIN_TOLERANCE", "PARTIAL_SETTLEMENT", "UNMATCHED_MISSING", "LATE_SETTLEMENT", "FEE_MISMATCH", "DUPLICATE_LINE", "OVER_SETTLED", "NOT_SETTLEABLE"} <= got
    kinds = ("ORPHAN_LINE", "UNEXPECTED_BANK_ENTRY", "BANK_MISSING", "BANK_AMOUNT_MISMATCH", "REFUND_NOT_DEDUCTED")
    assert std.execute("SELECT count(DISTINCT exception_type) FROM analytics.exception WHERE exception_type = ANY(%s)", (list(kinds),)).fetchone()[0] == 5


def test_fee_rules_changed_over_time(std):
    assert std.execute("SELECT count(DISTINCT effective_from) FROM analytics.fee_rule").fetchone()[0] >= 2


def test_generator_is_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(a, scale=0.02); generate(b, scale=0.02)
    for f in sorted(a.glob("*.csv")):
        assert f.read_bytes() == (b / f.name).read_bytes(), f.name


def test_no_card_numbers_or_pii_columns(tmp_path):
    generate(tmp_path, scale=0.02)
    for f in tmp_path.glob("*.csv"):
        header = f.read_text().splitlines()[0].lower()
        assert not any(w in header for w in ("card_number", "pan", "email", "phone", "name_on", "account_number", "pin"))
