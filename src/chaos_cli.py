"""Top-level CLI launcher module (`python -m chaos_cli`)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from chaos_theory.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
