from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from outreach_skill.personalization import collect_candidates, generate_personalization, rank_candidates
from outreach_skill.profiles import prepare_icp, prepare_offer, segment_key
from outreach_skill.templates import PERSONALIZATION_VARIABLE, TemplateRegistry, generate_sequence, standard_template, validate_template


ROOT = Path(__file__).resolve().parents[1]


class PersonalizationAndTemplateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 7, 29, tzinfo=timezone.utc)
        self.offer = {
            "solution": {"value": "Можно показать проверяемый формат обзора процесса.", "status": "CONFIRMED"},
            "allowed_claims": ["Structured review is available."],
        }

    def test_profile_checks_ask_only_for_missing_critical_fields(self) -> None:
        result = prepare_icp({"name": "ICP", "geography": ["Exampleland"]})
        self.assertEqual(result.status, "NEEDS_INPUT")
        self.assertEqual(len(result.questions), 3)
        self.assertEqual(prepare_offer({}).status, "NEEDS_INPUT")
        self.assertEqual(segment_key("B2B software", "Revenue Operations", "HIRING_GROWTH"), "B2B software|Revenue Operations|HIRING_GROWTH")

    def test_evidence_first_candidates_rank_and_generate(self) -> None:
        facts = [
            {"type": "HIRING_GROWTH", "fact": "опубликовала вакансию Revenue Operations", "evidence_id": "evidence_1", "source_url": "https://fixture.example.test/jobs", "retrieved_at": "2026-07-28T00:00:00+00:00", "published_at": "2026-07-27T00:00:00+00:00", "specificity": 0.9, "offer_relevance": 0.8, "source_reliability": 0.8, "confidence": 0.8},
            {"type": "TECHNOLOGY", "fact": "использует fixture platform", "evidence_id": "evidence_2", "source_id": "fixture-2", "retrieved_at": "2026-07-28T00:00:00+00:00", "published_at": "2026-06-10T00:00:00+00:00", "specificity": 0.4, "offer_relevance": 0.4, "source_reliability": 0.6, "confidence": 0.6},
        ]
        ranked = rank_candidates(collect_candidates("company_1", facts, now=self.now))
        self.assertEqual(ranked[0].selection_status, "SELECTED")
        self.assertEqual(ranked[1].selection_status, "ALTERNATE")
        output = generate_personalization("Fixture Co", ranked[0], self.offer)
        self.assertEqual(output["status"], "VALID")
        self.assertEqual(output["evidence_ids"], ["evidence_1"])
        self.assertIn("опубликовала вакансию", output["text"])

    def test_empty_or_stale_facts_cannot_generate_personalization(self) -> None:
        stale = collect_candidates("company_1", [{"type": "NEWS", "fact": "старый факт", "evidence_id": "evidence_old", "source_id": "old", "retrieved_at": "2024-01-01T00:00:00+00:00", "published_at": "2024-01-01T00:00:00+00:00", "specificity": 1, "offer_relevance": 1, "source_reliability": 1, "confidence": 1}], now=self.now)
        self.assertEqual(stale, ())
        self.assertEqual(generate_personalization("Fixture Co", None, self.offer)["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(generate_personalization("Fixture Co", None, {"solution": {"value": "x", "status": "CONFIRMED"}})["evidence_ids"], [])
        conflict = collect_candidates("company_1", [{"type": "NEWS", "fact": "conflicting fixture", "evidence_id": "evidence_conflict", "source_id": "fixture", "retrieved_at": "2026-07-28T00:00:00+00:00", "published_at": "2026-07-27T00:00:00+00:00", "specificity": 1, "offer_relevance": 1, "source_reliability": 1, "confidence": 1, "verification_status": "CONFLICTING"}], now=self.now)
        self.assertEqual(conflict, ())

    def test_standard_template_is_valid_and_keeps_literal_variable(self) -> None:
        template = standard_template()
        report = validate_template(template)
        self.assertTrue(report.valid, report.findings)
        self.assertIn(PERSONALIZATION_VARIABLE, template["emails"][0]["body_template"])
        registry = TemplateRegistry([template])
        self.assertEqual(registry.list(), (template["id"],))
        stored = json.loads((ROOT / "examples/synthetic/template-standard.json").read_text(encoding="utf-8"))
        self.assertEqual(stored, template)

    def test_invalid_template_is_rejected_before_use(self) -> None:
        broken = standard_template()
        broken["emails"][0]["body_template"] = "Здравствуйте."
        broken["emails"][1]["body_template"] = broken["emails"][0]["body_template"]
        report = validate_template(broken)
        self.assertFalse(report.valid)
        self.assertIn("EMAIL_1_MISSING_LITERAL_PERSONALIZATION_VARIABLE", report.findings)
        self.assertIn("FOLLOW_UP_REPEATS_EMAIL_1", report.findings)
        too_long = standard_template()
        too_long["emails"][0]["body_template"] = PERSONALIZATION_VARIABLE + " слово" * 121
        self.assertIn("EMAIL_1_OVER_120_WORDS", validate_template(too_long).findings)

    def test_sequence_has_exact_contract_and_does_not_render_standard_variable(self) -> None:
        selected = rank_candidates(collect_candidates("company_1", [{"type": "HIRING_GROWTH", "fact": "опубликовала вакансию Revenue Operations", "evidence_id": "evidence_1", "source_id": "fixture", "retrieved_at": "2026-07-28T00:00:00+00:00", "published_at": "2026-07-27T00:00:00+00:00", "specificity": 0.8, "offer_relevance": 0.8, "source_reliability": 0.8, "confidence": 0.8}], now=self.now))[0]
        personalization = generate_personalization("Fixture Co", selected, self.offer)
        row = generate_sequence({"record_id": "record_1", "company_name": "Fixture Co", "lpr_name": "Ada Fixture"}, standard_template(), personalization)
        self.assertEqual(row["qa_status"], "QA_PASS")
        self.assertEqual(row["email_2_delay_days"], 3)
        self.assertEqual(row["email_3_delay_days"], 5)
        self.assertIn(PERSONALIZATION_VARIABLE, row["email_1_body"])
