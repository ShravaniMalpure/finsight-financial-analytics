"""Measured timings + EXPLAIN plans. Writes reports/benchmark/*. Every number in docs comes from this file's output; nothing is estimated."""
from __future__ import annotations

import json
import os
import platform
import statistics
import time
from pathlib import Path

import psycopg

from finsight import db, load
from finsight.generate import EXTRACT_DATE, generate


def _ms(conn, sql, params=None, n=5):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); conn.execute(sql, params).fetchall(); ts.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(ts), 2), round(min(ts), 2), round(max(ts), 2)


def machine() -> dict:
    cpu = next((l.split(":")[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), platform.processor()) if os.path.exists("/proc/cpuinfo") else platform.processor()
    mem = next((int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if l.startswith("MemTotal")), None) if os.path.exists("/proc/meminfo") else None
    return {"cpu": cpu, "logical_cores": os.cpu_count(), "ram_mb": mem, "os": platform.platform(), "python": platform.python_version()}


def run(db_url: str, data_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {"machine": machine(), "note": "Single run on a shared cloud container; timings are indicative only (median of 5 unless stated)."}
    with db.connect(db_url, autocommit=True) as c:
        res["postgres"] = c.execute("SELECT version()").fetchone()[0]
        res["rows"] = dict(zip(["transactions", "settlement_lines", "bank_entries", "exceptions"], c.execute(
            "SELECT (SELECT count(*) FROM analytics.fact_payment), (SELECT count(*) FROM analytics.fact_settlement_line), (SELECT count(*) FROM analytics.fact_bank_ledger), (SELECT count(*) FROM analytics.exception)").fetchone()))
        as_of = c.execute("SELECT as_of FROM analytics.recon_run ORDER BY run_id DESC LIMIT 1").fetchone()[0]
        runs = []
        for _ in range(3):
            t = time.perf_counter(); c.execute("SELECT analytics.run_reconciliation(%s)", (as_of,)); runs.append(round((time.perf_counter() - t) * 1000))
        res["run_reconciliation_ms_3_runs"] = runs
        txn = c.execute("SELECT entity_id FROM analytics.exception WHERE entity_kind='TRANSACTION' AND exception_type='PARTIAL_SETTLEMENT' ORDER BY exception_id LIMIT 1").fetchone()[0]
        # index benefit on the drill-through path (txn_id -> lines)
        sql = "SELECT * FROM analytics.fact_settlement_line WHERE txn_id = %s"
        with_ix = _ms(c, sql, (txn,), 20)
        plan_after = "\n".join(r[0] for r in c.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, (txn,)).fetchall())
        c.execute("DROP INDEX analytics.ix_fsl_txn")
        no_ix = _ms(c, sql, (txn,), 20)
        plan_before = "\n".join(r[0] for r in c.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, (txn,)).fetchall())
        c.execute("CREATE INDEX ix_fsl_txn ON analytics.fact_settlement_line (txn_id)"); c.execute("ANALYZE analytics.fact_settlement_line")
        res["drillthrough_lines_for_one_txn_ms_median_min_max"] = {"without_index": no_ix, "with_index": with_ix}
        (out_dir / "plan_before.txt").write_text(plan_before, encoding="utf-8"); (out_dir / "plan_after.txt").write_text(plan_after, encoding="utf-8")
        q = {}
        for name in ("q01_daily_financial_bridge", "q03_settlement_gap_summary", "q07_rolling_7day_trend", "q09_time_to_settle", "q11_reconciliation_rate"):
            sqlq = (db.ROOT / "sql/questions" / f"{name}.sql").read_text(encoding="utf-8")
            q[name] = _ms(c, sqlq, None, 5)
            (out_dir / f"explain_{name}.txt").write_text("\n".join(r[0] for r in c.execute("EXPLAIN (ANALYZE, BUFFERS) " + sqlq).fetchall()), encoding="utf-8")
        res["questions_ms_median_min_max"] = q
    (out_dir / "benchmark.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    return res


def scale_test(scale: float, work: Path, out_dir: Path) -> dict:
    """Generate + load + reconcile a larger dataset in a throwaway database `finsight_bench`."""
    admin = psycopg.connect(db.url("postgres"), autocommit=True)
    admin.execute("DROP DATABASE IF EXISTS finsight_bench WITH (FORCE)"); admin.execute("CREATE DATABASE finsight_bench")
    t0 = time.perf_counter(); rows = generate(work, scale=scale); t_gen = time.perf_counter() - t0
    url = db.url("finsight_bench")
    t0 = time.perf_counter(); load.load_and_build(url, work, EXTRACT_DATE); t_load = time.perf_counter() - t0
    res = run(url, work, out_dir / f"scale_{scale:g}")
    res["scale"] = scale; res["generate_s"] = round(t_gen, 1); res["load_build_recon_s"] = round(t_load, 1); res["generated_rows"] = rows
    (out_dir / f"scale_{scale:g}.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    admin.execute("DROP DATABASE IF EXISTS finsight_bench WITH (FORCE)"); admin.close()
    return res
