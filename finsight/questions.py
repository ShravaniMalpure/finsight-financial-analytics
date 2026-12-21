"""Runs every sql/questions/q*.sql and saves real outputs as CSV (reports/outputs)."""
from __future__ import annotations

import csv
from pathlib import Path

from finsight import db


def run_all(db_url: str, out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    with db.connect(db_url) as conn:
        for f in sorted((db.ROOT / "sql" / "questions").glob("q*.sql")):
            params = {}
            if "%(exception_id)s" in f.read_text():
                row = conn.execute("SELECT exception_id FROM analytics.exception WHERE entity_kind = 'TRANSACTION' ORDER BY abs(impact_amount) DESC, exception_id LIMIT 1").fetchone()
                params = {"exception_id": row[0] if row else ""}
            cur = conn.execute(f.read_text(encoding="utf-8"), params or None)
            rows = cur.fetchall()
            with (out_dir / f"{f.stem}.csv").open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow([c.name for c in cur.description])
                w.writerows(rows)
            counts[f.stem] = len(rows)
    return counts
