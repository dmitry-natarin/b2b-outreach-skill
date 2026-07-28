"""Run the B2B outreach CLI from an installed package or a source checkout."""

from __future__ import annotations

import sys
from pathlib import Path


SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src"
if SOURCE_ROOT.is_dir():
    sys.path.insert(0, str(SOURCE_ROOT))

from outreach_skill.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
