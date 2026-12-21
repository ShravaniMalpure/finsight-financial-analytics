# Benchmarks (measured; nothing estimated)

Machine: cloud container, Intel Xeon @ 2.10 GHz, 4 logical cores, 16 GB RAM, Linux, PostgreSQL 16.15 (local, default config, no tuning), Python 3.13.18. Shared environment: treat timings as indicative, not as capacity claims. Raw numbers: `reports/benchmark/benchmark.json` (standard) and `scale_3.json` (3x). Plans: `plan_before.txt`, `plan_after.txt`, `explain_q*.txt`.

| Item | Standard (138,525 txns, 128,845 lines) | 3x scale (416,547 txns, 387,349 lines) |
|---|---|---|
| Generate CSVs | ~4 s (one measured run) | 11.0 s |
| Load + rebuild + reconcile (one transaction, first run) | ~29 s (one measured run) | 89.7 s |
| `analytics.run_reconciliation` (3 runs) | 6.04 s, 5.96 s, 5.88 s | 27.3 s, 24.7 s, 13.1 s (spread: other work was running) |
| Q01 daily bridge, median of 5 | 132 ms | 302 ms |
| Q03 gap summary | 170 ms | 228 ms |
| Q07 rolling 7-day | 64 ms | 87 ms |
| Q09 time to settle (median, p95) | 255 ms | 589 ms |
| Q11 reconciliation rate | 123 ms | 211 ms |

**Justified index (drill-through "lines for one transaction"):** `ix_fsl_txn` on `fact_settlement_line(txn_id)`. Median of 20 runs: **10.13 ms without** (sequential scan, 128,844 rows removed by filter) vs **0.13 ms with** it on the standard set; at 3x: 28.59 ms vs 0.15 ms. The query is used by the exception drill-through, so it runs per click.

Run-to-run noise: an earlier identical run on the same machine gave 4.5 to 5.0 s for reconciliation, 97 ms for Q01 and 8.49 ms vs 0.12 ms for the index test, so differences of up to about 2x between runs are noise, not signal. The 3x column is from a separate run.

Limits: single machine, single user, default PostgreSQL settings, warm cache, one dataset shape. No claim is made about throughput, concurrency or enterprise scale. The 3x run is the largest tested; larger sizes were not tried.
