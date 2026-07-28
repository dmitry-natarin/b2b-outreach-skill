from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "SKILL.md",
    "README.md",
    "agents/openai.yaml",
    "pyproject.toml",
    "config.example.json",
    "schemas/outreach-contracts.schema.json",
    "references/workflows.md",
    "references/source-adapters.md",
    "references/safety-and-review.md",
    "references/statuses.md",
    "references/personalization-and-templates.md",
    "assets/csv-templates/canonical-columns.json",
    "docs/development.md",
    "scripts/dev/build_package.py",
)


class StructureTests(unittest.TestCase):
    def test_required_skill_files_exist(self) -> None:
        missing = [path for path in REQUIRED_FILES if not (ROOT / path).is_file()]
        self.assertEqual(missing, [])

    def test_skill_frontmatter_has_required_keys(self) -> None:
        lines = (ROOT / "SKILL.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "---")
        self.assertTrue(any(line.startswith("name:") for line in lines[1:10]))
        self.assertTrue(any(line.startswith("description:") for line in lines[1:10]))

    def test_safe_config_disables_external_writes(self) -> None:
        config = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
        self.assertFalse(config["source_policy"]["allow_external_api"])
        self.assertFalse(config["source_policy"]["allow_sending"])
