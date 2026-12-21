# CLAUDE.md - how to resume

Resume with: "Read CLAUDE.md and PROGRESS.md, verify current state, continue the next milestone."

- Database: `DATABASE_URL` (default `postgresql://analyst:analyst@localhost:5432/finsight`; local demo credentials only). Tests create/drop `finsight_test`; the 3x benchmark uses `finsight_bench`.
- Full rebuild: `python -m finsight all` (generate -> load -> questions -> snapshot -> benchmark). Single steps: `generate | load | questions | snapshot | benchmark`.
- Tests: `python -m pytest -q`; lint: `ruff check .`.
- Rules: data is synthetic and must be labelled so; never claim results that were not produced by a run; no secrets; do not push or publish without the owner's approval; never fake a .pbix or screenshots.
- Layout: `sql/schema` (migrations, never edit after applying), `sql/transform` (build + reconcile functions), `sql/questions` (one SELECT per file with a header comment: question, grain), `tests/fixtures` (hand-calculated), `docs/powerbi` (model, DAX, wireframes).
- Grains: payment = transaction; settlement line = allocation line (1:N to payment, may be duplicated or orphan); batch = processor x currency x date; exception = open review item. Never join lines to payments before aggregating.
- If you change a rule in `20_reconcile.sql`: update hand-calculated expectations in `tests/test_hand_calculated.py` *by hand first*, then re-run everything and refresh outputs.
