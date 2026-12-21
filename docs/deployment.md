# Deployment status (be precise about what is verified)

| Level | Status |
|---|---|
| Local run (PostgreSQL 16 + Python) | **Verified** in the build environment: `python -m finsight all`, 45+ tests passing. |
| Streamlit demo locally | **Verified** by `tests/test_app_smoke.py` (all 5 pages x 2 currencies render, via Streamlit's AppTest). Not opened in a real browser by Claude. |
| Docker Compose (`docker-compose.yml`, `Dockerfile`) | **Written, never executed** (no Docker daemon in the build environment). Expect to debug once. |
| GitHub Actions (`.github/workflows/ci.yml`) | **Written, never run** (nothing was pushed). |
| Public hosting | **Not done.** Not verified: current limits/price of any host. |

## Public demo path (when you decide to publish)
The demo reads only `demo_snapshot/*.csv` (about 1.6 MB, aggregates + exception queue, synthetic). No database, no credentials, no write endpoint.
1. `python -m finsight snapshot` (needs the local database) refreshes the snapshot; commit `demo_snapshot/`.
2. Option A, Streamlit Community Cloud: connect the repo, main file `app/streamlit_app.py`, requirements from `requirements.txt`. **Check the current limits, account requirements and price yourself before relying on it** (not verified here).
3. Option B, Docker: `docker build -t finsight-demo . && docker run -p 8501:8501 finsight-demo` (health endpoint `/_stcore/health`).
4. Smoke check after deploy: open the URL, confirm the "SYNTHETIC DATA" banner, switch currency, open Exception Investigation.
Snapshot limitation: it is a static copy as of the reconciliation date in `demo_snapshot/meta.json`; the sidebar shows it. It does not update when the database changes.

Troubleshooting: `Snapshot not found` -> run the snapshot command or set `FINSIGHT_SNAPSHOT`; `psycopg.OperationalError` -> check `DATABASE_URL` and that PostgreSQL is running (`docker compose up -d db`).
