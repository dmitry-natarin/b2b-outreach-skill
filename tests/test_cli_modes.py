from __future__ import annotations

import unittest

from outreach_skill.cli import build_parser


class CliModeTests(unittest.TestCase):
    def test_all_documented_modes_parse(self) -> None:
        parser = build_parser()
        commands = (
            ["run-config", "defaults"], ["run-config", "intake"], ["run-config", "intake", "--known", "known.json"], ["run-config", "validate", "--config", "run-config.json"],
            ["icp", "use", "--input", "fixture.json"], ["icp", "create", "--input", "fixture.json"], ["icp", "update", "--input", "fixture.json"],
            ["offer", "use", "--input", "fixture.json"], ["offer", "create", "--input", "fixture.json"], ["offer", "update", "--input", "fixture.json"],
            ["companies", "discover", "--query", "fixture", "--mock-source", "fixture.json"],
            ["companies", "deduplicate", "--input", "fixture.csv", "--output", "output"],
            ["csv", "audit-and-correct", "--input", "fixture.csv", "--output", "output"],
            ["contacts", "enrich", "--input", "fixture.json"],
            ["personalization", "collect", "--company-id", "company_1", "--facts", "facts.json"],
            ["personalization", "rank", "--company-id", "company_1", "--facts", "facts.json"],
            ["personalization", "generate", "--company-id", "company_1", "--company-name", "Fixture", "--facts", "facts.json", "--offer", "offer.json"],
            ["templates", "list"], ["templates", "load", "--input", "template.json"], ["templates", "create", "--input", "template.json"], ["templates", "validate", "--input", "template.json"],
            ["sequence", "generate", "--record", "record.json", "--template", "template.json", "--personalization", "personalization.json"],
            ["pipeline", "full", "--config", "pipeline.json", "--output", "output"], ["dry-run", "--config", "pipeline.json"],
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(callable(parser.parse_args(command).handler))
