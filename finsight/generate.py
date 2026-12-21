"""Deterministic synthetic data generator for FinSight.

Everything produced here is SYNTHETIC: fictional processors, merchants and
reference IDs. No card numbers, bank accounts or personal data are generated.

Output: CSV files in <out_dir>/ (reference tables + raw source extracts).
Money is written as fixed 2-decimal strings computed with Decimal.
"""
from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from finsight.calendar import BusinessCalendar

SEED = 20261221
START = date(2025, 9, 1)
END = date(2026, 11, 30)          # last transaction business date
EXTRACT_DATE = date(2026, 12, 3)  # settlement / bank files contain data up to this date
IST = timezone(timedelta(hours=5, minutes=30))
CENT = Decimal("0.01")

PROCESSORS = [
    # processor_id, name (fictional), settlement lag in business days
    ("P01", "Kestrel Payments (fictional)", 1),
    ("P02", "Lotus Gateway (fictional)", 2),
    ("P03", "Harbor Rails (fictional)", 1),
]
METHODS = [("UPI", "UPI"), ("CARD", "Card"), ("NETBANKING", "Net banking"), ("WALLET", "Wallet")]
CATEGORIES = {
    "Grocery": (6.2, 0.7), "Electronics": (8.3, 0.8), "Fashion": (7.3, 0.7),
    "Travel": (8.6, 0.7), "Education": (8.0, 0.5), "Food delivery": (5.9, 0.5),
}
REGIONS = ["North", "South", "East", "West"]
FAILURE_REASONS = {
    "UPI": ["INVALID_VPA", "ISSUER_DECLINED", "TIMEOUT", "INSUFFICIENT_FUNDS"],
    "CARD": ["ISSUER_DECLINED", "INSUFFICIENT_FUNDS", "RISK_DECLINED", "AUTH_EXPIRED"],
    "NETBANKING": ["BANK_UNAVAILABLE", "TIMEOUT", "USER_ABANDONED"],
    "WALLET": ["INSUFFICIENT_FUNDS", "TIMEOUT"],
}
# Illustrative holiday list for the business-day calendar. NOT an official bank-holiday list.
HOLIDAYS = [
    ("2025-10-02", "Illustrative holiday A"), ("2025-10-21", "Illustrative holiday B"),
    ("2025-12-25", "Illustrative holiday C"), ("2026-01-26", "Illustrative holiday D"),
    ("2026-03-04", "Illustrative holiday E"), ("2026-04-03", "Illustrative holiday F"),
    ("2026-08-15", "Illustrative holiday G"), ("2026-10-02", "Illustrative holiday H"),
    ("2026-11-09", "Illustrative holiday I"), ("2026-12-25", "Illustrative holiday J"),
]
# fee agreements: (processor, method, currency) -> [(effective_from, bps, fixed_fee)]
FEE_CHANGE = date(2026, 4, 1)


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def fee_rules() -> list[dict]:
    base_bps = {"UPI": 0, "CARD": 190, "NETBANKING": 140, "WALLET": 160}
    fixed = {"UPI": "0.00", "CARD": "0.00", "NETBANKING": "3.00", "WALLET": "0.00"}
    rows, rid = [], 1
    for pid, _, _ in PROCESSORS:
        adj = {"P01": 0, "P02": 10, "P03": -10}[pid]
        for m, _ in METHODS:
            bps1 = max(base_bps[m] + adj, 0)
            # renegotiated agreement from FEE_CHANGE (UPI moves from 0 to 15 bps on P02 only)
            bps2 = bps1 - 15 if m == "CARD" else (15 if (m == "UPI" and pid == "P02") else bps1)
            rows.append(dict(fee_rule_id=f"FR{rid:03d}", processor_id=pid, method=m, currency="INR",
                             effective_from=START - timedelta(days=31), effective_to=FEE_CHANGE - timedelta(days=1),
                             fee_bps=bps1, fixed_fee=fixed[m])); rid += 1
            rows.append(dict(fee_rule_id=f"FR{rid:03d}", processor_id=pid, method=m, currency="INR",
                             effective_from=FEE_CHANGE, effective_to=date(2099, 12, 31),
                             fee_bps=bps2, fixed_fee=fixed[m])); rid += 1
        # USD card acquiring for international merchants
        rows.append(dict(fee_rule_id=f"FR{rid:03d}", processor_id=pid, method="CARD", currency="USD",
                         effective_from=START - timedelta(days=31), effective_to=date(2099, 12, 31),
                         fee_bps=290, fixed_fee="0.30")); rid += 1
    return rows


def expected_fee(rules: list[dict], pid: str, method: str, cur: str, d: date, amount: Decimal) -> Decimal:
    for r in rules:
        if (r["processor_id"], r["method"], r["currency"]) == (pid, method, cur) and r["effective_from"] <= d <= r["effective_to"]:
            return money(amount * Decimal(r["fee_bps"]) / Decimal(10000) + Decimal(r["fixed_fee"]))
    raise KeyError((pid, method, cur, d))


@dataclass
class Txn:
    txn_id: str
    merchant_id: str
    processor_id: str
    method: str
    currency: str
    amount: Decimal
    created_at: datetime  # UTC
    status: str
    failure_reason: str
    business_date: date


def _write(path: Path, header: list[str], rows) -> int:
    n = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])
            n += 1
    return n


def generate(out_dir: Path, scale: float = 1.0, seed: int = SEED) -> dict[str, int]:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    cal = BusinessCalendar({date.fromisoformat(d) for d, _ in HOLIDAYS})
    rules = fee_rules()

    # ---------------- reference data ----------------
    merchants = []
    for i in range(1, 61):
        intl = i > 55
        cat = rng.choice(list(CATEGORIES))
        merchants.append(dict(merchant_id=f"M{i:04d}", merchant_name=f"Synthetic Merchant {i:03d}",
                              category=cat, region="International" if intl else rng.choice(REGIONS),
                              processor_id=PROCESSORS[(i - 1) % 3][0], currency="USD" if intl else "INR",
                              weight=rng.paretovariate(1.6)))
    mweights = [m["weight"] for m in merchants]

    # ---------------- transactions ----------------
    txns: list[Txn] = []
    seq = 0
    d = START
    days = (END - START).days + 1
    target_per_day = 272 * scale
    while d <= END:
        month_f = {10: 1.25, 11: 1.3, 12: 1.1, 3: 1.05}.get(d.month, 1.0)
        dow_f = [0.95, 0.92, 0.95, 1.0, 1.1, 1.2, 1.12][d.weekday()]
        growth = 0.9 + 0.2 * ((d - START).days / days)
        n = int(rng.gauss(target_per_day * month_f * dow_f * growth, 12 * scale ** 0.5))
        for _ in range(max(n, 0)):
            seq += 1
            m = rng.choices(merchants, weights=mweights)[0]
            cur = m["currency"]
            method = "CARD" if cur == "USD" else rng.choices(["UPI", "CARD", "NETBANKING", "WALLET"], [55, 25, 10, 10])[0]
            mu, sd = CATEGORIES[m["category"]]
            amt = money(min(rng.lognormvariate(mu, sd), 250000)) if cur == "INR" else money(min(rng.lognormvariate(3.6, 0.8), 3000))
            amt = max(amt, Decimal("1.00"))
            hour = min(int(abs(rng.gauss(15, 4.5))), 23)
            local = datetime.combine(d, time(hour, rng.randrange(60), rng.randrange(60)), IST)
            r = rng.random()
            fail_p = 0.08 + (0.04 if method == "UPI" and d.weekday() >= 5 else 0)
            if r < fail_p:
                status, reason = "FAILED", rng.choice(FAILURE_REASONS[method])
            elif r < fail_p + 0.015:
                status, reason = "REVERSED", ""
            elif r < fail_p + 0.035:
                status, reason = "REFUNDED", ""
            elif r < fail_p + 0.040 or (d >= END - timedelta(days=1) and rng.random() < 0.3):
                status, reason = "PENDING", ""
            else:
                status, reason = "SUCCESS", ""
            txns.append(Txn(f"TXN{seq:08d}", m["merchant_id"], m["processor_id"], method, cur, amt,
                            local.astimezone(timezone.utc), status, reason, d))
        d += timedelta(days=1)

    # ---------------- refunds & disputes ----------------
    refunds, disputes = [], []
    rseq = dseq = 0
    for t in txns:
        if t.status == "REFUNDED" or (t.status == "SUCCESS" and rng.random() < 0.02):
            rseq += 1
            full = t.status == "REFUNDED"
            amt = t.amount if full else money(t.amount * Decimal(rng.choice([10, 20, 25, 50])) / 100)
            when = t.created_at + timedelta(days=rng.randint(1, 20), hours=rng.randint(0, 12))
            if when.astimezone(IST).date() <= END:
                refunds.append([f"RFD{rseq:07d}", t.txn_id, amt, t.currency, when.isoformat(),
                                "FULL" if full else "PARTIAL", when.astimezone(IST).date()])
        if t.status == "SUCCESS" and rng.random() < 0.002:
            dseq += 1
            opened = t.created_at + timedelta(days=rng.randint(5, 40))
            if opened.astimezone(IST).date() <= END:
                disputes.append([f"DSP{dseq:06d}", t.txn_id, t.amount, t.currency, opened.isoformat(),
                                 rng.choice(["WON", "LOST", "OPEN"])])

    # ---------------- settlement lines ----------------
    lines = []  # (line_id, settle_date, processor, currency, txn_id, refund_id, type, gross, fee, net)
    lseq = 0
    counts = {"split": 0, "partial": 0, "missing": 0, "late": 0, "fee_mismatch": 0, "precision": 0,
              "over": 0, "duplicate": 0, "orphan": 0}

    def add_line(sd, pid, cur, txn_id, refund_id, typ, gross, fee):
        nonlocal lseq
        lseq += 1
        lines.append([f"SL{lseq:09d}", sd, pid, cur, txn_id, refund_id, typ, gross, fee, gross - fee])

    lag = {p: l for p, _, l in PROCESSORS}
    for t in txns:
        if t.status not in ("SUCCESS", "REFUNDED"):
            continue
        exp = cal.expected_settlement_date(t.business_date, lag[t.processor_id])
        fee = expected_fee(rules, t.processor_id, t.method, t.currency, t.business_date, t.amount)
        r = rng.random()
        if r < 0.008:
            counts["missing"] += 1
            continue
        sd, gross = exp, t.amount
        if r < 0.038:
            sd = cal.add_business_days(exp, rng.randint(1, 5)); counts["late"] += 1
        elif r < 0.041:
            fee = money(fee + t.amount * Decimal(rng.choice([25, 40, 60])) / 10000 + Decimal("1.00")); counts["fee_mismatch"] += 1
        elif r < 0.046:
            gross = t.amount + rng.choice([Decimal("0.01"), Decimal("-0.01"), Decimal("0.02"), Decimal("-0.03")]); counts["precision"] += 1
        elif r < 0.047:
            gross = t.amount + Decimal(rng.choice([10, 25, 100])); counts["over"] += 1
        if sd > EXTRACT_DATE:
            continue
        if rng.random() < 0.012 and t.amount >= Decimal("100"):
            # split settlement across two consecutive batches; fee charged on first line
            part = money(t.amount * Decimal(rng.choice([40, 50, 60])) / 100)
            add_line(sd, t.processor_id, t.currency, t.txn_id, None, "SALE", part, fee)
            sd2 = cal.add_business_days(sd, 1)
            if rng.random() < 0.25:
                counts["partial"] += 1           # second half never arrives
            elif sd2 <= EXTRACT_DATE:
                add_line(sd2, t.processor_id, t.currency, t.txn_id, None, "SALE", gross - part, Decimal("0.00"))
                counts["split"] += 1
            continue
        add_line(sd, t.processor_id, t.currency, t.txn_id, None, "SALE", gross, fee)
        if rng.random() < 0.002:
            add_line(sd, t.processor_id, t.currency, t.txn_id, None, "SALE", gross, fee); counts["duplicate"] += 1

    txn_by_id = {t.txn_id: t for t in txns}
    for rf in refunds:
        t = txn_by_id[rf[1]]
        if rng.random() < 0.01:
            continue  # refund never deducted in settlement
        sd = cal.expected_settlement_date(rf[6], lag[t.processor_id])
        if sd <= EXTRACT_DATE:
            add_line(sd, t.processor_id, t.currency, t.txn_id, rf[0], "REFUND", -rf[2], Decimal("0.00"))

    # orphan lines: references that do not exist in the transaction extract
    for i in range(int(40 * scale) or 1):
        p = rng.choice(PROCESSORS)[0]
        sd = cal.add_business_days(START, rng.randint(5, 300))
        amt = money(rng.lognormvariate(6.5, 0.8))
        add_line(sd, p, "INR", f"TXNX{i:07d}", None, "SALE", amt, money(amt * Decimal("0.015")))
        counts["orphan"] += 1

    # ---------------- batches & bank ledger ----------------
    batches = {}
    for ln in lines:
        key = (ln[2], ln[3], ln[1])
        batches.setdefault(key, []).append(ln)
    batch_rows, line_rows, bank_rows = [], [], []
    bseq = eseq = 0
    for (pid, cur, sd), bl in sorted(batches.items(), key=lambda kv: (kv[0][2], kv[0][0], kv[0][1])):
        bseq += 1
        batch_id = f"BAT-{pid}-{cur}-{sd:%Y%m%d}"
        ref = f"SREF{seed % 1000:03d}{bseq:06d}"
        batch_rows.append([batch_id, pid, cur, sd.isoformat(), ref])
        for ln in bl:
            line_rows.append([ln[0], batch_id, ln[4], ln[5] or "", ln[6], ln[7], ln[8], ln[9]])
        total = sum((ln[9] for ln in bl), Decimal("0.00"))
        r = rng.random()
        if r < 0.005:
            continue  # bank credit missing
        vd = sd if rng.random() < 0.9 else cal.add_business_days(sd, 1)
        if vd > EXTRACT_DATE:
            continue
        if r < 0.010:
            total = total - Decimal(rng.choice([50, 120, 500]))  # short credit
        eseq += 1
        bank_rows.append([f"BNK{eseq:07d}", vd.isoformat(), cur, total, ref, f"SETTLEMENT {pid}"])
    for i in range(int(12 * scale) or 1):
        eseq += 1
        vd = cal.add_business_days(START, rng.randint(10, 300))
        bank_rows.append([f"BNK{eseq:07d}", vd.isoformat(), "INR", money(rng.uniform(100, 20000)),
                          f"MISC{i:05d}", "UNIDENTIFIED CREDIT"])

    # ---------------- raw transaction extract with injected bad records ----------------
    raw_txn = []
    for t in txns:
        raw_txn.append([t.txn_id, t.merchant_id, t.method, t.currency, t.amount, t.created_at.isoformat(),
                        t.status, t.failure_reason])
    bad = {"exact_duplicate": 0, "conflicting_duplicate": 0, "negative_amount": 0, "unknown_currency": 0,
           "missing_merchant": 0, "unknown_merchant": 0, "bad_timestamp": 0}
    extra = []
    for row in raw_txn:
        r = rng.random()
        if r < 0.002:
            extra.append(list(row)); bad["exact_duplicate"] += 1
        elif r < 0.0025:
            dup = list(row); dup[4] = row[4] + Decimal("1.00"); extra.append(dup); bad["conflicting_duplicate"] += 1
    raw_txn.extend(extra)
    for i in range(int(25 * scale) or 1):
        base = list(rng.choice(raw_txn))
        base[0] = f"TXNB{i:07d}"
        kind = rng.choice(["negative_amount", "unknown_currency", "missing_merchant", "unknown_merchant", "bad_timestamp"])
        if kind == "negative_amount": base[4] = -base[4]
        elif kind == "unknown_currency": base[3] = "XXX"
        elif kind == "missing_merchant": base[1] = ""
        elif kind == "unknown_merchant": base[1] = "M9999"
        else: base[5] = "2026-13-45T99:00:00"
        bad[kind] += 1
        raw_txn.append(base)
    rng.shuffle(raw_txn)

    # ---------------- write ----------------
    out = {}
    out["processors"] = _write(out_dir / "processors.csv", ["processor_id", "processor_name", "settlement_lag_bd"], PROCESSORS)
    out["methods"] = _write(out_dir / "methods.csv", ["method", "method_name"], METHODS)
    out["merchants"] = _write(out_dir / "merchants.csv", ["merchant_id", "merchant_name", "category", "region", "processor_id", "currency"],
                              [[m[k] for k in ("merchant_id", "merchant_name", "category", "region", "processor_id", "currency")] for m in merchants])
    out["fee_rules"] = _write(out_dir / "fee_rules.csv", ["fee_rule_id", "processor_id", "method", "currency", "effective_from", "effective_to", "fee_bps", "fixed_fee"],
                              [list(r.values()) for r in rules])
    out["holidays"] = _write(out_dir / "holidays.csv", ["holiday_date", "holiday_name"], HOLIDAYS)
    out["transactions"] = _write(out_dir / "transactions.csv", ["txn_id", "merchant_id", "method", "currency", "amount", "created_at", "status", "failure_reason"], raw_txn)
    out["refunds"] = _write(out_dir / "refunds.csv", ["refund_id", "txn_id", "amount", "currency", "refunded_at", "refund_type"], [r[:6] for r in refunds])
    out["disputes"] = _write(out_dir / "disputes.csv", ["dispute_id", "txn_id", "amount", "currency", "opened_at", "outcome"], disputes)
    out["settlement_batches"] = _write(out_dir / "settlement_batches.csv", ["batch_id", "processor_id", "currency", "settlement_date", "bank_reference"], batch_rows)
    out["settlement_lines"] = _write(out_dir / "settlement_lines.csv", ["line_id", "batch_id", "txn_id", "refund_id", "line_type", "gross_amount", "fee_amount", "net_amount"], line_rows)
    out["bank_ledger"] = _write(out_dir / "bank_ledger.csv", ["entry_id", "value_date", "currency", "amount", "reference", "description"], bank_rows)
    (out_dir / "GENERATION_SUMMARY.txt").write_text(
        "SYNTHETIC DATA - FinSight generator\n"
        f"seed={seed} scale={scale} txn_dates={START}..{END} extract_date={EXTRACT_DATE}\n"
        f"rows={out}\ninjected_settlement_issues={counts}\ninjected_bad_txn_records={bad}\n", encoding="utf-8")
    return out
