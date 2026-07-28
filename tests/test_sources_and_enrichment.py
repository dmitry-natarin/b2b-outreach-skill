from __future__ import annotations

import unittest

from outreach_skill.capabilities import detect_capabilities
from outreach_skill.enrichment import discover_companies, eligible_for_enrichment, enrich_record, infer_email_pattern, resolve_claim, select_lpr
from outreach_skill.evidence import EvidenceLedger
from outreach_skill.scoring import score_fit_and_trigger
from outreach_skill.sources import AdapterReply, MockAdapter, SourceDocument, SourceRegistration, SourceRegistry, SourceRunner, SourceStatus


def registry_with(*adapters: tuple[SourceRegistration, MockAdapter]) -> SourceRegistry:
    registry = SourceRegistry(detect_capabilities({"OUTREACH_CAP_WEB_SEARCH": "enabled"}))
    for entry, adapter in adapters:
        registry.register(entry, adapter)
    return registry


class SourceAndEnrichmentTests(unittest.TestCase):
    def test_capability_detection_is_conservative(self) -> None:
        snapshot = detect_capabilities({})
        self.assertTrue(snapshot.supports("provided_file"))
        self.assertFalse(snapshot.supports("web_search"))
        self.assertFalse(snapshot.supports("external_api"))

    def test_waterfall_falls_back_and_caches_success(self) -> None:
        unavailable = MockAdapter("first", "web_search", {"q": AdapterReply(SourceStatus.TIMEOUT)})
        found = MockAdapter("second", "web_search", {"q": AdapterReply(SourceStatus.SUCCESS, (SourceDocument("fixture://one", "fixture fact", {"company_name": "Fixture Co"}),))})
        runner = SourceRunner(registry_with(
            (SourceRegistration("first", "web_search", priority=1), unavailable),
            (SourceRegistration("second", "web_search", priority=2), found),
        ), max_attempts=1)
        first, adapter_id = runner.search_waterfall("web_search", "q")
        second, _ = runner.search_waterfall("web_search", "q")
        self.assertEqual((first.status, adapter_id), (SourceStatus.SUCCESS, "second"))
        self.assertEqual(second.status, SourceStatus.SUCCESS)
        self.assertEqual(found.calls, 1)

    def test_cache_keeps_strategy_contexts_independent(self) -> None:
        adapter = MockAdapter("fixture", "web_search", {"q": AdapterReply(SourceStatus.SUCCESS, (SourceDocument("fixture://one", "fixture", {"company_name": "Fixture"}),))})
        runner = SourceRunner(registry_with((SourceRegistration("fixture", "web_search"), adapter)))
        runner.search_waterfall("web_search", "q", {"strategy": "identity"})
        runner.search_waterfall("web_search", "q", {"strategy": "trigger"})
        self.assertEqual(adapter.calls, 2)

    def test_failure_statuses_do_not_create_facts(self) -> None:
        for status in (SourceStatus.AUTH_REQUIRED, SourceStatus.FORBIDDEN, SourceStatus.NOT_FOUND, SourceStatus.RATE_LIMITED, SourceStatus.TIMEOUT, SourceStatus.QUOTA_EXHAUSTED, SourceStatus.EMPTY):
            adapter = MockAdapter("fixture", "web_search", {"q": AdapterReply(status)})
            result = discover_companies("q", SourceRunner(registry_with((SourceRegistration("fixture", "web_search"), adapter)), max_attempts=1), EvidenceLedger())
            self.assertEqual(result.candidates, (), status.value)
            self.assertEqual(result.status, "NOT_VERIFIED", status.value)

    def test_quota_stops_before_extra_adapter_calls(self) -> None:
        adapter = MockAdapter("limited", "web_search", {"q": AdapterReply(SourceStatus.TIMEOUT)})
        runner = SourceRunner(registry_with((SourceRegistration("limited", "web_search", max_calls=1), adapter)), max_attempts=2)
        reply, _ = runner.search_waterfall("web_search", "q")
        self.assertEqual(reply.status, SourceStatus.QUOTA_EXHAUSTED)
        self.assertEqual(adapter.calls, 1)

    def test_cost_limit_stops_before_adapter_call(self) -> None:
        adapter = MockAdapter("priced", "web_search", {"q": AdapterReply(SourceStatus.SUCCESS)})
        runner = SourceRunner(registry_with((SourceRegistration("priced", "web_search", cost_per_call=2.0), adapter)), max_total_cost=1.0)
        reply, _ = runner.search_waterfall("web_search", "q")
        self.assertEqual(reply.status, SourceStatus.QUOTA_EXHAUSTED)
        self.assertEqual(adapter.calls, 0)

    def test_discovery_creates_evidence_and_never_invents_fields(self) -> None:
        adapter = MockAdapter("fixture", "web_search", {"q": AdapterReply(SourceStatus.SUCCESS, (
            SourceDocument("https://fixture.example.test/about", "A synthetic public page.", {"company_name": "Fixture Co", "domain": "fixture.example.test"}),
            SourceDocument("fixture://ignored", "A fixture without company name.", {}),
        ))})
        ledger = EvidenceLedger()
        result = discover_companies("q", SourceRunner(registry_with((SourceRegistration("fixture", "web_search"), adapter))), ledger)
        self.assertEqual(result.status, "COMPLETED")
        self.assertEqual(result.candidates[0]["company_name"], "Fixture Co")
        self.assertEqual(len(ledger.records()), 1)

    def test_evidence_requires_locator_and_excerpt(self) -> None:
        ledger = EvidenceLedger()
        with self.assertRaises(ValueError):
            ledger.observe(subject_id="company_1", field_path="/domain", value_snapshot="fixture.example.test", source_type="manual", source_url=None, source_id=None, excerpt="fact", adapter_id="manual")
        with self.assertRaises(ValueError):
            ledger.observe(subject_id="company_1", field_path="/domain", value_snapshot="fixture.example.test", source_type="manual", source_url=None, source_id="note_1", excerpt="", adapter_id="manual")

    def test_dedupe_and_suppression_gate_precedes_enrichment(self) -> None:
        adapter = MockAdapter("fixture", "web_search", {"*": AdapterReply(SourceStatus.SUCCESS)})
        runner = SourceRunner(registry_with((SourceRegistration("fixture", "web_search"), adapter)))
        blocked = enrich_record({"record_id": "record_1", "dedupe_status": "DUPLICATE_OF", "suppression_status": "CLEAR"}, runner, EvidenceLedger())
        self.assertEqual(blocked["status"], "MANUAL_REVIEW")
        self.assertEqual(adapter.calls, 0)
        self.assertTrue(eligible_for_enrichment({"dedupe_status": "UNIQUE", "suppression_status": "CLEAR"}))

    def test_conflicts_pattern_and_lpr_selection_are_conservative(self) -> None:
        ledger = EvidenceLedger()
        claim = resolve_claim((
            SourceDocument("fixture://a", "First fixture", {"title": "VP Sales"}),
            SourceDocument("fixture://b", "Second fixture", {"title": "CMO"}),
        ), "title", ledger, "person_1", "fixture")
        self.assertEqual(claim["status"], "CONFLICT")
        self.assertEqual(infer_email_pattern("Ada", "Fixture", "fixture.example.test")["status"], "LIKELY")
        selection = select_lpr([{"full_name": "Second", "candidate_rank": 2}, {"full_name": "First", "candidate_rank": 1}])
        self.assertEqual(selection["primary"]["full_name"], "First")
        self.assertEqual(len(selection["send_candidates"]), 1)
        self.assertEqual(len(selection["alternates"]), 1)
        stale = select_lpr([{"full_name": "Old Fixture", "candidate_rank": 1, "current_company_relation_status": "STALE"}])
        self.assertEqual(stale["status"], "MANUAL_REVIEW")

    def test_fit_and_trigger_keep_reasons_and_hard_exclusions(self) -> None:
        scored = score_fit_and_trigger({"industry": "SaaS", "trigger": "hiring"}, {
            "fit_rules": [{"field": "industry", "value": "SaaS", "weight": 2}],
            "trigger_rules": [{"field": "trigger", "value": "hiring", "weight": 1}],
            "hard_exclusions": [{"field": "industry", "value": "Gambling"}],
        })
        self.assertEqual(scored["fit"].score, 1.0)
        self.assertIn("MATCH:trigger", scored["trigger"].reasons)
        self.assertEqual(scored["priority"].status, "HIGH")
        excluded = score_fit_and_trigger({"industry": "Gambling"}, {"fit_rules": [], "trigger_rules": [], "hard_exclusions": [{"field": "industry", "value": "Gambling"}]})
        self.assertEqual(excluded["fit"].status, "DISQUALIFIED")
