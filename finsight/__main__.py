"""CLI: python -m finsight <command>. Commands: generate, load, report, snapshot, benchmark, all."""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from finsight import db
from finsight.generate import EXTRACT_DATE, generate


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="finsight")
    ap.add_argument("command", choices=["generate", "load", "questions", "snapshot", "benchmark", "all"])
    ap.add_argument("--data", default="data/standard")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--as-of", default=str(EXTRACT_DATE))
    a = ap.parse_args(argv)
    data = Path(a.data)
    as_of = date.fromisoformat(a.as_of)
    if a.command in ("generate", "all"):
        print("generate:", generate(data, scale=a.scale))
    if a.command in ("load", "all"):
        from finsight import load
        print("load:", json.dumps(load.load_and_build(db.url(), data, as_of), default=str))
    if a.command in ("questions", "all"):
        from finsight import questions
        print("questions:", questions.run_all(db.url(), Path("reports/outputs")))
    if a.command in ("snapshot", "all"):
        from finsight import snapshot
        print("snapshot:", snapshot.build(db.url(), Path("demo_snapshot"), Path("powerbi_export")))
    if a.command in ("benchmark", "all"):
        from finsight import benchmark
        print("benchmark:", benchmark.run(db.url(), data, Path("reports/benchmark")))


if __name__ == "__main__":
    main()
