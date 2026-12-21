# PROGRESS

| Milestone | Status | Evidence |
|---|---|---|
| 1. Skeleton, schema, plan | done | `sql/schema/001-002`, `PLAN.md` |
| 2. Generator, loader, quarantine | done | 138,915 raw txns -> 138,525 valid; 391 rows quarantined or de-duplicated (`reports/outputs/q17_*.csv`) |
| 3. Reconciliation SQL | done | `sql/transform/20_reconcile.sql`; 11 exception types in queue |
| 4. 18 analytics questions | done | `sql/questions/`, `reports/outputs/` |
| 5. Fixture + tests | done | `python -m pytest -q` -> 45 passed (re-run after a clean database rebuild) |
| 6. Snapshot, Power BI export/specs, Streamlit demo | done (demo smoke-tested; .pbix NOT built) | `demo_snapshot/`, `docs/powerbi/`, `tests/test_app_smoke.py` |
| 7. Benchmarks, CI file, docs | done (CI never run on GitHub) | `docs/benchmark.md`, `reports/benchmark/` |

## Known gaps
- Docker/Compose not executed (no Docker daemon in the build environment); GitHub Actions never run (nothing pushed).
- No public deployment; no Power BI report or screenshots (owner builds them).
- No license chosen (owner's decision). No Git repository initialised by Claude.
- Streamlit demo verified with Streamlit's AppTest, not opened in a real browser.
- Standard dataset is generated on demand into `data/` (git-ignored, ~20 MB), not committed.
