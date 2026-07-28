from __future__ import annotations

import json
from pathlib import Path
import shutil
import unittest

from outreach_skill.pipeline import PipelineError, dry_run, run_full


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT.parents[1] / "work" / "pipeline-tests"


def example_config() -> dict[str, object]:
    return {
        "icp": json.loads((ROOT / "examples/synthetic/icp.json").read_text(encoding="utf-8")),
        "offer": json.loads((ROOT / "examples/synthetic/offer.json").read_text(encoding="utf-8")),
        "template": json.loads((ROOT / "examples/synthetic/template-standard.json").read_text(encoding="utf-8")),
        "record": {"record_id": "record_fixture", "company_name": "Fixture Co", "lpr_name": "Ada Fixture", "dedupe_status": "UNIQUE", "suppression_status": "CLEAR"},
        "facts": [{"type": "HIRING_GROWTH", "fact": "опубликовала вакансию Revenue Operations", "evidence_id": "evidence_fixture", "source_url": "https://fixture.example.test/jobs", "retrieved_at": "2026-07-29T00:00:00+00:00", "published_at": "2026-07-28T00:00:00+00:00", "specificity": 0.9, "offer_relevance": 0.8, "source_reliability": 0.8, "confidence": 0.8}],
    }


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.config_path = WORK / "pipeline.json"
        self.config_path.write_text(json.dumps(example_config(), ensure_ascii=False), encoding="utf-8")

    def test_dry_run_has_no_write_or_external_actions(self) -> None:
        result = dry_run(self.config_path)
        self.assertEqual(result.report["status"], "DRY_RUN")
        self.assertEqual(result.report["external_actions"], [])
        self.assertEqual(result.report["write_actions"], [])

    def test_full_pipeline_exports_and_resumes(self) -> None:
        output = WORK / "output"
        first = run_full(self.config_path, output, WORK)
        second = run_full(self.config_path, output, WORK)
        self.assertEqual(first.report["status"], "COMPLETED")
        self.assertTrue(second.resumed)
        self.assertTrue((output / "outreach_sequences.csv").is_file())
        self.assertTrue((output / "manual_review.csv").is_file())
        content = (output / "outreach_sequences.csv").read_text(encoding="utf-8")
        self.assertIn("{{персонализация}}", content)

    def test_missing_evidence_routes_to_review_without_sequence(self) -> None:
        config = example_config()
        config["facts"] = []
        self.config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        output = WORK / "review-output"
        result = run_full(self.config_path, output, WORK)
        self.assertEqual(result.report["status"], "COMPLETED_WITH_REVIEW")
        self.assertEqual(result.report["counts"]["sequence_rows"], 0)
        self.assertIn("INSUFFICIENT_EVIDENCE", (output / "manual_review.csv").read_text(encoding="utf-8"))

    def test_suppression_gate_never_exports_sequence(self) -> None:
        config = example_config()
        config["record"]["suppression_status"] = "MATCHED"
        self.config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        output = WORK / "suppressed-output"
        result = run_full(self.config_path, output, WORK)
        self.assertEqual(result.report["counts"]["sequence_rows"], 0)
        self.assertIn("DEDUPE_OR_SUPPRESSION_GATE", (output / "manual_review.csv").read_text(encoding="utf-8"))

    def test_output_cannot_escape_approved_root(self) -> None:
        with self.assertRaises(PipelineError) as context:
            run_full(self.config_path, ROOT / "unsafe-output", WORK)
        self.assertEqual(context.exception.code, "OUTPUT_PATH_DENIED")
