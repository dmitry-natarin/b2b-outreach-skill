from __future__ import annotations

import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
TEST_TEMP_ROOT = Path(os.environ.get("OUTREACH_TEST_TMPDIR", ROOT.parents[1] / "work" / "test-tmp"))

from outreach_skill.csv_audit import CsvAuditError, audit_csv


def read_output(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class CsvAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        TEST_TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=TEST_TEMP_ROOT)
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write(self, name: str, content: str) -> Path:
        path = self.root / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_bom_cyrillic_and_input_integrity(self) -> None:
        source = self.write(
            "input.csv",
            "\ufeffcompany_name;domain;website;email;lpr_name;lpr_title\n"
            "  Тестовая Компания  ; WWW.Example.Test ; Example.Test/path/ ; User@EXAMPLE.test ; Иван  Иванов ; Head  of Sales \n",
        )
        original = source.read_bytes()
        result = audit_csv(source, self.root / "out")
        self.assertEqual(source.read_bytes(), original)
        rows = read_output(result.corrected_master)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["normalized_company_name"], "тестовая компания")
        self.assertEqual(rows[0]["normalized_domain"], "example.test")
        self.assertEqual(rows[0]["normalized_email"], "user@example.test")
        self.assertEqual(rows[0]["email_status"], "UNKNOWN")
        self.assertTrue(result.corrected_master.read_bytes().startswith(b"\xef\xbb\xbf"))
        findings = read_output(result.verification_report)
        self.assertTrue(any(row["status"] == "CORRECTED" for row in findings))
        review = read_output(result.manual_review)
        self.assertTrue(any(row["reason"] == "SUPPRESSION_NOT_CHECKED" for row in review))

    def test_exact_duplicate_is_removed_but_reported(self) -> None:
        source = self.write(
            "duplicates.csv",
            "company_name,domain,email\nExample One,example.test,user@example.test\nExample One,EXAMPLE.TEST,USER@example.test\n",
        )
        result = audit_csv(source, self.root / "out")
        self.assertEqual(len(read_output(result.corrected_master)), 1)
        findings = read_output(result.verification_report)
        self.assertTrue(any(row["reason"] == "EXACT_DUPLICATE" for row in findings))

    def test_same_brand_different_domain_requires_review(self) -> None:
        source = self.write(
            "brands.csv",
            "company_name,domain,email\nExample Brand,one.test,user@one.test\nExample Brand,two.test,user@two.test\n",
        )
        result = audit_csv(source, self.root / "out")
        self.assertEqual(len(read_output(result.corrected_master)), 2)
        review = read_output(result.manual_review)
        self.assertTrue(any(row["reason"] == "SAME_BRAND_DIFFERENT_DOMAIN" for row in review))

    def test_suppression_is_applied_before_master_output(self) -> None:
        source = self.write("input.csv", "company_name,domain,email\nExample One,one.test,user@one.test\nExample Two,two.test,user@two.test\n")
        suppression = self.write("suppression.csv", "email\nuser@one.test\n")
        result = audit_csv(source, self.root / "out", suppression)
        rows = read_output(result.corrected_master)
        self.assertEqual([row["company_name"] for row in rows], ["Example Two"])
        findings = read_output(result.verification_report)
        self.assertTrue(any(row["reason"] == "SUPPRESSED_EMAIL" for row in findings))

    def test_email_edge_statuses_are_preserved_for_review(self) -> None:
        source = self.write(
            "emails.csv",
            "company_name,domain,email,email_status\nBad,bad.test,not-an-email,\nCatch,catch.test,catch@catch.test,CATCH_ALL\nUnknown,unknown.test,,\n",
        )
        result = audit_csv(source, self.root / "out")
        rows = read_output(result.corrected_master)
        self.assertEqual([row["email_status"] for row in rows], ["INVALID", "CATCH_ALL", "UNKNOWN"])
        review = read_output(result.manual_review)
        reasons = {row["reason"] for row in review}
        self.assertIn("INVALID_EMAIL_SYNTAX", reasons)
        self.assertIn("EMAIL_CATCH_ALL", reasons)
        self.assertIn("EMAIL_UNKNOWN", reasons)
        invalid = next(row for row in review if row["reason"] == "INVALID_EMAIL_SYNTAX")
        self.assertEqual(invalid["original_value"], "not-an-email")

    def test_empty_and_malformed_csv_fail_explicitly(self) -> None:
        empty = self.write("empty.csv", "")
        malformed = self.write("malformed.csv", "company_name,email\nExample,\"unterminated\n")
        with self.assertRaisesRegex(CsvAuditError, "header"):
            audit_csv(empty, self.root / "empty-out")
        with self.assertRaisesRegex(CsvAuditError, "malformed"):
            audit_csv(malformed, self.root / "bad-out")

    def test_repeated_runs_are_equivalent_and_resume(self) -> None:
        source = self.write("input.csv", "company_name,domain,email\nExample,example.test,user@example.test\n")
        first = audit_csv(source, self.root / "first")
        second = audit_csv(source, self.root / "second")
        self.assertFalse(first.resumed)
        self.assertFalse(second.resumed)
        for first_path, second_path in (
            (first.corrected_master, second.corrected_master),
            (first.verification_report, second.verification_report),
            (first.manual_review, second.manual_review),
            (first.checkpoint, second.checkpoint),
        ):
            self.assertEqual(first_path.read_bytes(), second_path.read_bytes())
        resumed = audit_csv(source, self.root / "first")
        self.assertTrue(resumed.resumed)
