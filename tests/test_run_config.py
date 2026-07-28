from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from outreach_skill.pipeline import PipelineError, dry_run, run_full
from outreach_skill.run_config import default_run_config, resolve_run_config, validate_run_config


ROOT = Path(__file__).resolve().parents[1]


class RunConfigTests(unittest.TestCase):
    def test_defaults_are_explicit_and_resolve_to_polza_profiles(self) -> None:
        config = validate_run_config(default_run_config())
        resolved = resolve_run_config(config, base_dir=ROOT)
        self.assertEqual(config["country"], "RU")
        self.assertEqual(config["company_language"], "ru")
        self.assertEqual(config["email_language"], "ru")
        self.assertEqual(config["report_language"], "ru")
        self.assertEqual(config["target_verified_companies"], 50)
        self.assertEqual(config["initial_overfetch_ratio"], 1.2)
        self.assertEqual(resolved.icp["id"], "icp-polza-agency-default")
        self.assertEqual(resolved.offer["id"], "offer-polza-agency-default")

    def test_uploaded_valid_profiles_have_priority(self) -> None:
        config = default_run_config()
        config["icp"] = {"mode": "UPLOADED", "profile_id": None, "path": "icp.json"}
        config["offer"] = {"mode": "UPLOADED", "profile_id": None, "path": "offer.json"}
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "icp.json").write_text((ROOT / "examples/synthetic/icp.json").read_text(encoding="utf-8"), encoding="utf-8")
            (directory / "offer.json").write_text((ROOT / "examples/synthetic/offer.json").read_text(encoding="utf-8"), encoding="utf-8")
            resolved = resolve_run_config(config, base_dir=directory)
        self.assertEqual(resolved.icp_source, "UPLOADED")
        self.assertEqual(resolved.offer_source, "UPLOADED")
        self.assertEqual(resolved.icp["id"], "icp-synthetic-001")
        self.assertEqual(resolved.offer["id"], "offer-synthetic-001")

    def test_default_dry_run_receives_campaign_context_without_writes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "run-config.json"
            path.write_text(json.dumps(default_run_config()), encoding="utf-8")
            result = dry_run(path)
        self.assertEqual(result.report["status"], "DRY_RUN")
        self.assertEqual(result.report["external_actions"], [])
        self.assertEqual(result.report["write_actions"], [])
        self.assertEqual(result.report["campaign"]["country"], "RU")
        self.assertEqual(result.report["campaign"]["target_verified_companies"], 50)

    def test_invalid_config_stops_before_any_external_or_output_action(self) -> None:
        invalid = default_run_config()
        invalid["target_verified_companies"] = 0
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "run-config.json"
            path.write_text(json.dumps(invalid), encoding="utf-8")
            with self.assertRaises(PipelineError) as context:
                dry_run(path)
        self.assertEqual(context.exception.code, "INVALID_RUN_CONFIG")

    def test_valid_campaign_config_reports_target_not_reached_without_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / "run-config.json"
            output = directory / "output"
            path.write_text(json.dumps(default_run_config()), encoding="utf-8")
            result = run_full(path, output, directory)
            self.assertEqual(result.report["status"], "TARGET_NOT_REACHED")
            self.assertEqual(result.report["target_progress"]["deficit"], 50)
            self.assertTrue(output.exists())


if __name__ == "__main__":
    unittest.main()
