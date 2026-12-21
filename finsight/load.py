"""Idempotent, transaction-safe loader: CSV -> raw.* via COPY, then raw -> analytics rebuild + reconciliation.

Idempotency: each raw table remembers the SHA-256 of the file it was loaded from (raw.load_log). Re-loading an identical file is a no-op;
a changed file replaces that table's contents. Everything happens in one transaction, so a failure leaves the previous state intact.
"""
from __future__ import annotations

from pathlib import Path

import psycopg

from finsight import db

# table -> csv columns (same order as the file header; row_no is generated)
TABLES = {
    "processors": ["processor_id", "processor_name", "settlement_lag_bd"],
    "methods": ["method", "method_name"],
    "merchants": ["merchant_id", "merchant_name", "category", "region", "processor_id", "currency"],
    "fee_rules": ["fee_rule_id", "processor_id", "method", "currency", "effective_from", "effective_to", "fee_bps", "fixed_fee"],
    "holidays": ["holiday_date", "holiday_name"],
    "transactions": ["txn_id", "merchant_id", "method", "currency", "amount", "created_at", "status", "failure_reason"],
    "refunds": ["refund_id", "txn_id", "amount", "currency", "refunded_at", "refund_type"],
    "disputes": ["dispute_id", "txn_id", "amount", "currency", "opened_at", "outcome"],
    "settlement_batches": ["batch_id", "processor_id", "currency", "settlement_date", "bank_reference"],
    "settlement_lines": ["line_id", "batch_id", "txn_id", "refund_id", "line_type", "gross_amount", "fee_amount", "net_amount"],
    "bank_ledger": ["entry_id", "value_date", "currency", "amount", "reference", "description"],
}


def load_raw(conn: psycopg.Connection, data_dir: Path) -> dict[str, str]:
    result = {}
    log = {r[0]: r[1] for r in conn.execute("SELECT table_name, file_sha256 FROM raw.load_log")}
    for table, cols in TABLES.items():
        f = data_dir / f"{table}.csv"
        digest = db.sha256(f)
        if log.get(table) == digest:
            result[table] = "unchanged"
            continue
        conn.execute(f"TRUNCATE raw.{table} RESTART IDENTITY")
        collist = ", ".join(cols)
        with conn.cursor() as cur, f.open("rb") as fh:
            with cur.copy(f"COPY raw.{table} ({collist}) FROM STDIN WITH (FORMAT csv, HEADER true)") as cp:
                while chunk := fh.read(1 << 20):
                    cp.write(chunk)
        n = conn.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]
        conn.execute("INSERT INTO raw.load_log (table_name, file_sha256, row_count) VALUES (%s,%s,%s) "
                     "ON CONFLICT (table_name) DO UPDATE SET file_sha256 = EXCLUDED.file_sha256, row_count = EXCLUDED.row_count, loaded_at = now()", (table, digest, n))
        result[table] = f"loaded {n}"
    return result


def install_transforms(conn: psycopg.Connection) -> None:
    for f in sorted((db.ROOT / "sql" / "transform").glob("*.sql")):
        conn.execute(f.read_text(encoding="utf-8"))


def build(conn: psycopg.Connection, as_of, amount_tol="0.05", fee_tol="0.05") -> int:
    install_transforms(conn)
    conn.execute("SELECT analytics.build_from_raw()")
    return conn.execute("SELECT analytics.run_reconciliation(%s, %s, %s)", (as_of, amount_tol, fee_tol)).fetchone()[0]


def load_and_build(db_url: str, data_dir: Path, as_of) -> dict:
    with db.connect(db_url) as conn:  # one transaction: commits only on success
        applied = db.migrate(conn)
        loaded = load_raw(conn, data_dir)
        run_id = build(conn, as_of)
    return {"migrations": applied, "raw": loaded, "run_id": run_id}
