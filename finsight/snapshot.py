"""Builds (1) the small read-only demo snapshot used by the public Streamlit demo and (2) the typed Power BI export.
Both come from the same tested SQL (sql/questions + analytics tables). The snapshot contains aggregates and the exception queue only: no credentials, no DB access needed to view it.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from finsight import db

LABEL = "SYNTHETIC DATA - fictional processor, merchants and reference IDs. Not real transactions."
SNAPSHOT_QUESTIONS = {
    "daily_bridge": "q01_daily_financial_bridge", "method_trends": "q02_method_monthly_trends", "gap_summary": "q03_settlement_gap_summary",
    "failure_reasons": "q06_failure_reason_analysis", "rolling_7d": "q07_rolling_7day_trend", "fee_check": "q08_fee_agreement_check",
    "time_to_settle": "q09_time_to_settle", "recon_rate": "q11_reconciliation_rate", "pending": "q12_pending_balances",
    "merchant_rank": "q13_merchant_exception_rate", "disputes": "q14_dispute_rate", "bank_recon": "q15_bank_reconciliation",
    "anomalies": "q16_anomaly_flags", "data_quality": "q17_data_quality_summary", "line_bridge": "q18_money_conservation_bridge",
}
POWERBI = {
    "dim_date": "SELECT date_key, year, month, month_start, week_start, day_name, is_business_day FROM analytics.dim_date ORDER BY 1",
    "dim_processor": "SELECT processor_id, processor_name, settlement_lag_bd FROM analytics.dim_processor ORDER BY 1",
    "dim_method": "SELECT method, method_name FROM analytics.dim_method ORDER BY 1",
    "dim_status": "SELECT status, is_settleable, sort_order FROM analytics.dim_status ORDER BY sort_order",
    "dim_merchant": "SELECT merchant_id, merchant_name, category, region, processor_id, currency FROM analytics.dim_merchant ORDER BY 1",
    "fact_payment": """SELECT p.txn_id, p.merchant_id, p.processor_id, p.method, p.currency, p.amount, p.business_date, p.status, coalesce(p.failure_reason,'') AS failure_reason,
                       p.expected_settlement_date, p.expected_fee, t.classification, t.n_lines, t.gross_allocated, t.fee_allocated, t.variance_amount, t.fee_variance,
                       t.last_settlement_date, t.late_bd, t.is_due FROM analytics.fact_payment p JOIN analytics.recon_txn t USING (txn_id) ORDER BY 1""",
    "fact_settlement_line": """SELECT l.line_id, l.batch_id, l.txn_id, l.line_type, l.gross_amount, l.fee_amount, l.net_amount, l.settlement_date, l.processor_id, l.currency, r.line_class
                       FROM analytics.fact_settlement_line l JOIN analytics.recon_line r USING (line_id) ORDER BY 1""",
    "fact_refund": "SELECT f.refund_id, f.txn_id, f.amount, f.currency, f.business_date, f.refund_type, f.expected_settlement_date, r.classification, r.settled_amount FROM analytics.fact_refund f JOIN analytics.recon_refund r USING (refund_id) ORDER BY 1",
    "fact_settlement_batch": "SELECT b.batch_id, b.processor_id, b.currency, b.settlement_date, r.classification, r.batch_net, r.bank_amount, r.difference, r.bank_lag_bd FROM analytics.settlement_batch b JOIN analytics.recon_batch r USING (batch_id) ORDER BY 1",
    "fact_exception": "SELECT exception_id, exception_type, entity_kind, entity_id, processor_id, merchant_id, currency, impact_amount, due_date, age_days, aging_bucket, severity, queue_status, reason_code, reason_text FROM analytics.exception ORDER BY 1",
}


def _dump(conn, sql: str, path: Path, params=None) -> int:
    cur = conn.execute(sql, params or None)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([c.name for c in cur.description])
        for row in cur:
            w.writerow(["" if v is None else v for v in row]); n += 1
    return n


def build(db_url: str, snap_dir: Path, pbi_dir: Path) -> dict:
    snap_dir.mkdir(parents=True, exist_ok=True)
    pbi_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with db.connect(db_url) as conn:
        for name, qn in SNAPSHOT_QUESTIONS.items():
            counts[f"snapshot/{name}"] = _dump(conn, (db.ROOT / "sql/questions" / f"{qn}.sql").read_text(encoding="utf-8"), snap_dir / f"{name}.csv")
        counts["snapshot/exceptions"] = _dump(conn, POWERBI["fact_exception"], snap_dir / "exceptions.csv")
        as_of, tol, ftol, dur = conn.execute("SELECT as_of, amount_tolerance, fee_tolerance, duration_ms FROM analytics.recon_run ORDER BY run_id DESC LIMIT 1").fetchone()
        meta = {"label": LABEL, "as_of": str(as_of), "amount_tolerance": str(tol), "fee_tolerance": str(ftol), "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "transactions": conn.execute("SELECT count(*) FROM analytics.fact_payment").fetchone()[0],
                "settlement_lines": conn.execute("SELECT count(*) FROM analytics.fact_settlement_line").fetchone()[0],
                "date_range": [str(d) for d in conn.execute("SELECT min(business_date), max(business_date) FROM analytics.fact_payment").fetchone()],
                "note": "Snapshot of aggregates and the exception queue from the local PostgreSQL pipeline; it does not update itself."}
        (snap_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        for name, sql in POWERBI.items():
            counts[f"powerbi/{name}"] = _dump(conn, sql, pbi_dir / f"{name}.csv")
    (pbi_dir / "README.txt").write_text(LABEL + "\nTyped CSV export for Power BI Desktop. See docs/powerbi/setup_guide.md.\n", encoding="utf-8")
    return counts
