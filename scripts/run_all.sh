#!/usr/bin/env bash
# macOS/Linux: full local run. Windows PowerShell equivalent: scripts/run_all.ps1
set -euo pipefail
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL="${DATABASE_URL:-postgresql://analyst:analyst@localhost:5432/finsight}"
python -m finsight all
python -m pytest -q
