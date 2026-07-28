"""Stable paths for the formal contracts bundled with the Skill."""

from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = PACKAGE_ROOT.parents[1]
SCHEMA_PATH = REPOSITORY_ROOT / "schemas" / "outreach-contracts.schema.json"
