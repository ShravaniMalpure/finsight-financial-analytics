# Windows PowerShell: full local run (PostgreSQL via `docker compose up -d db` or a local install).
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
if (-not $env:DATABASE_URL) { $env:DATABASE_URL = "postgresql://analyst:analyst@localhost:5432/finsight" }
python -m finsight all
python -m pytest -q
