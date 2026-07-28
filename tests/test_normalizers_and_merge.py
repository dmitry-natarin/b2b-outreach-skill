from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from outreach_skill.merge import ProvenancedValue, merge_values
from outreach_skill.normalizers import email_syntax_status, normalize_domain, normalize_email, normalize_url


class NormalizerTests(unittest.TestCase):
    def test_domain_url_and_email_normalization(self) -> None:
        self.assertEqual(normalize_domain(" WWW.Example.ТЕСТ "), "example.xn--e1aybc")
        self.assertEqual(normalize_url("Example.Test/path/"), "https://example.test/path")
        self.assertEqual(normalize_email(" User@EXAMPLE.test "), "user@example.test")

    def test_email_status_is_syntax_only(self) -> None:
        self.assertEqual(email_syntax_status("user@example.test"), "UNKNOWN")
        self.assertEqual(email_syntax_status("not-an-email"), "INVALID")
        self.assertEqual(email_syntax_status(""), "UNKNOWN")

    def test_normalizers_are_idempotent(self) -> None:
        for value in (" WWW.Example.Test ", "пример.тест", "user@example.test"):
            self.assertEqual(normalize_domain(normalize_domain(value)), normalize_domain(value))
        for value in ("User@EXAMPLE.test", " invalid ", ""):
            self.assertEqual(normalize_email(normalize_email(value)), normalize_email(value))


class MergeTests(unittest.TestCase):
    def test_equal_values_merge_with_all_provenance(self) -> None:
        merged = merge_values(
            [ProvenancedValue("Example Test", "source-a"), ProvenancedValue(" example test ", "source-b")],
            lambda value: value.strip().casefold(),
        )
        self.assertEqual(merged.status, "CONFIRMED")
        self.assertEqual(merged.value, "Example Test")
        self.assertEqual(merged.source_ids, ("source-a", "source-b"))

    def test_conflict_is_not_silently_merged(self) -> None:
        merged = merge_values(
            [ProvenancedValue("First", "source-a"), ProvenancedValue("Second", "source-b")],
            lambda value: value.strip().casefold(),
        )
        self.assertEqual(merged.status, "CONFLICT")
        self.assertIsNone(merged.value)
