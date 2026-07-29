from __future__ import annotations

import json
from pathlib import Path
import shutil
import unittest
import zipfile

from outreach_skill.pipeline import run_full
from outreach_skill.run_config import default_run_config
from outreach_skill.safety import evaluate_target_gate


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parents[1] / "work" / "target-loop-tests"


def candidate(number: int, **changes: object) -> dict[str, object]:
    value: dict[str, object] = {
        "record_id": f"candidate-{number}", "company_id": f"company-{number}", "domain": f"company-{number}.example.test",
        "company_name": f"Компания {number}", "website": f"https://company-{number}.example.test", "lpr_name": f"ЛПР {number}",
        "lpr_title": "Коммерческий директор", "email": f"person{number}@company-{number}.example.test", "personalization": "Подтверждённый факт.",
        "company_status": "CONFIRMED", "website_status": "CONFIRMED", "country": "RU", "company_language": "ru",
        "icp_status": "CONFIRMED", "segment": "B2B SaaS", "lpr_status": "LPR_VERIFIED",
        "email_status": "VERIFIED", "email_type": "PERSONAL_BUSINESS", "evidence_status": "CONFIRMED",
        "evidence_ids": [f"evidence-{number}"], "evidence_retrieved_at": "2026-07-29T00:00:00Z",
        "personalization_status": "VALID", "qa_status": "QA_PASS",
        "suppression_status": "CLEAR", "blocking_review_items": 0,
    }
    value.update(changes)
    return value


def campaign(target: int, batches: list[list[dict[str, object]]]) -> dict[str, object]:
    config = default_run_config()
    config.update({"id": "target-loop-fixture", "target_verified_companies": target, "segments": ["B2B SaaS"], "candidate_batches": batches})
    return config


class TargetGateTests(unittest.TestCase):
    def test_only_a_full_strict_gate_can_increase_target(self) -> None:
        result = evaluate_target_gate(candidate(1), country="RU", company_language="ru", allowed_segments=("B2B SaaS",))
        self.assertTrue(result.eligible_for_target)
        for invalid in ("LIKELY", "CATCH_ALL", "UNKNOWN", "PROBABLE", "CONFLICT", "MANUAL_REVIEW", "INSUFFICIENT_EVIDENCE"):
            result = evaluate_target_gate(candidate(2, email_status=invalid), country="RU", company_language="ru", allowed_segments=("B2B SaaS",))
            self.assertFalse(result.eligible_for_target, invalid)
        role_email = evaluate_target_gate(candidate(3, email_type="ROLE_BASED"), country="RU", company_language="ru", allowed_segments=("B2B SaaS",))
        self.assertFalse(role_email.eligible_for_target)

    def test_status_flags_cannot_replace_required_values_or_evidence_date(self) -> None:
        for changes in ({"company_name": "", "company_id": ""}, {"website": "", "domain": ""},
                        {"lpr_name": ""}, {"email": ""}, {"evidence_retrieved_at": ""}):
            self.assertFalse(evaluate_target_gate(candidate(9, **changes), country="RU", company_language="ru",
                                                  allowed_segments=("B2B SaaS",)).eligible_for_target)


class TargetLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)

    def run_campaign(self, name: str, config: dict[str, object]):
        config_path = WORK / f"{name}.json"
        output = WORK / name
        config_path.write_text(json.dumps(config), encoding="utf-8")
        return run_full(config_path, output, WORK), output, config_path

    def test_x50_plans_at_least_sixty_candidates_and_accepts_overtarget(self) -> None:
        batch = [candidate(index) for index in range(1, 61)]
        result, output, _ = self.run_campaign("x50", campaign(50, [batch]))
        self.assertEqual(result.report["status"], "TARGET_REACHED")
        self.assertEqual(result.report["target_progress"]["initial_candidate_target"], 60)
        self.assertEqual(result.report["target_progress"]["verified_count"], 60)
        self.assertTrue((output / "verification_gate_results.jsonl").is_file())
        target_csv = output / "target_companies.csv"
        self.assertTrue(target_csv.is_file())
        content = target_csv.read_bytes()
        self.assertTrue(content.startswith(b"\xef\xbb\xbf"))
        self.assertIn("Компания", content.decode("utf-8-sig").splitlines()[0])
        self.assertEqual(len(content.decode("utf-8-sig").splitlines()) - 1, 60)

    def test_low_yield_uses_second_larger_iteration(self) -> None:
        first = [candidate(1)] + [candidate(index, email_status="UNKNOWN") for index in range(2, 5)]
        second = [candidate(index) for index in range(5, 8)]
        result, output, _ = self.run_campaign("second-iteration", campaign(3, [first, second]))
        entries = [json.loads(line) for line in (output / "iteration_results.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(result.report["status"], "TARGET_REACHED")
        self.assertEqual(len(entries), 2)
        self.assertGreaterEqual(entries[1]["planned_candidates"], 3)
        self.assertEqual(result.report["target_progress"]["verified_count"], 4)

    def test_exhaustion_reports_exact_target_not_reached_deficit(self) -> None:
        result, output, _ = self.run_campaign("exhausted", campaign(2, [[candidate(1), candidate(2, suppression_status="MATCHED"), candidate(3, email_status="UNKNOWN")]]))
        self.assertEqual(result.report["status"], "TARGET_NOT_REACHED")
        self.assertEqual(result.report["target_progress"]["deficit"], 1)
        self.assertEqual(result.report["stop_reason"], "STRATEGIES_EXHAUSTED")
        self.assertIn("STRATEGIES_EXHAUSTED", result.report["reasons"])
        self.assertTrue((output / "manual_review.csv").is_file())

    def test_resume_is_idempotent_and_does_not_duplicate_companies(self) -> None:
        config = campaign(1, [[candidate(1), candidate(2)]])
        first, output, config_path = self.run_campaign("resume", config)
        second = run_full(config_path, output, WORK)
        self.assertFalse(first.resumed)
        self.assertTrue(second.resumed)
        self.assertEqual(first.report["target_progress"]["verified_count"], second.report["target_progress"]["verified_count"])
        self.assertEqual(len((output / "iteration_results.jsonl").read_text(encoding="utf-8").splitlines()), 1)

    def test_xlsx_has_only_one_russian_target_sheet(self) -> None:
        config = campaign(1, [[candidate(1)]])
        config["output"] = {"root": "./outputs", "format": "XLSX"}
        result, output, _ = self.run_campaign("xlsx", config)
        target_xlsx = output / "target_companies.xlsx"
        self.assertEqual(result.report["user_export"], target_xlsx.name)
        with zipfile.ZipFile(target_xlsx) as archive:
            workbook = archive.read("xl/workbook.xml").decode("utf-8")
            sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        self.assertIn('name="Целевые компании"', workbook)
        self.assertEqual(workbook.count("<sheet "), 1)
        self.assertIn("Компания", sheet)


if __name__ == "__main__":
    unittest.main()
