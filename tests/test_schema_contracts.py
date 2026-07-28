from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "outreach-contracts.schema.json"
EXAMPLES = {
    "ICP": ROOT / "examples" / "synthetic" / "icp.json",
    "Offer": ROOT / "examples" / "synthetic" / "offer.json",
    "EmailTemplate": ROOT / "examples" / "synthetic" / "template-standard.json",
}
REQUIRED_DEFINITIONS = {
    "ICP", "Offer", "Company", "Person", "EmailAddress", "Evidence", "Trigger",
    "PersonalizationCandidate", "Personalization", "EmailTemplate", "EmailSequence",
    "AuditFinding", "SuppressionRecord", "RunMetadata", "ManualReviewItem",
}


class SchemaContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with SCHEMA_PATH.open(encoding="utf-8") as schema_file:
            cls.schema = json.load(schema_file)

    def test_schema_is_valid_draft_2020_12(self) -> None:
        Draft202012Validator.check_schema(self.schema)

    def test_all_s01_entities_are_defined(self) -> None:
        self.assertTrue(REQUIRED_DEFINITIONS.issubset(self.schema["$defs"]))

    def test_synthetic_examples_validate(self) -> None:
        for definition, path in EXAMPLES.items():
            with self.subTest(definition=definition), path.open(encoding="utf-8") as example_file:
                example = json.load(example_file)
                wrapper = {
                    "$schema": self.schema["$schema"],
                    "$ref": f"#/$defs/{definition}",
                    "$defs": self.schema["$defs"],
                }
                Draft202012Validator(wrapper).validate(example)


if __name__ == "__main__":
    unittest.main()
