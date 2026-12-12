#!/usr/bin/env python3
"""Reusable helper script for running a bounded Chaos Theory probe and saving JSON-LD + HTML."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from chaos_theory.engine import ChaosEngine
from chaos_theory.reports import render_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a bounded Chaos Theory probe.")
    parser.add_argument("--workspace", default=".", help="Workspace root")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic seed")
    parser.add_argument("--dry-run", action="store_true", help="Read-only simulation")
    parser.add_argument("--html-out", help="Optional path for HTML dossier")
    args = parser.parse_args()

    engine = ChaosEngine(args.workspace)
    report = engine.run_experiment(seed=args.seed, dry_run=args.dry_run)
    print(render_report(report, fmt="text", no_color=True, verbose=True))

    if args.html_out:
        out_path = Path(args.html_out)
        out_path.write_text(render_report(report, fmt="html"), encoding="utf-8")
        print(f"\nHTML Dossier saved to: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
