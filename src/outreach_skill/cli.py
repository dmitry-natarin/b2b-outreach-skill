"""Command-line interface for deterministic local workflows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .capabilities import detect_capabilities
from .csv_audit import CsvAuditError, audit_csv
from .enrichment import discover_companies
from .evidence import EvidenceLedger
from .sources import AdapterReply, MockAdapter, SourceDocument, SourceRegistration, SourceRegistry, SourceRunner, SourceStatus


def _audit_command(arguments: argparse.Namespace) -> int:
    try:
        result = audit_csv(
            input_path=Path(arguments.input),
            output_dir=Path(arguments.output),
            suppression_path=Path(arguments.suppression) if arguments.suppression else None,
            output_root=Path(arguments.output_root) if arguments.output_root else None,
        )
    except CsvAuditError as error:
        print(json.dumps({"status": "FAILED", "code": error.code, "message": str(error)}))
        return 2
    print(json.dumps({
        "status": "COMPLETED",
        "resumed": result.resumed,
        "corrected_master": str(result.corrected_master),
        "verification_report": str(result.verification_report),
        "manual_review": str(result.manual_review),
        "checkpoint": str(result.checkpoint),
    }))
    return 0


def _add_audit_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--input", required=True, help="Read-only UTF-8 CSV input.")
    parser.add_argument("--output", required=True, help="New or resumable output directory.")
    parser.add_argument("--suppression", help="Optional UTF-8 CSV suppression list.")
    parser.add_argument("--output-root", help="Approved parent directory for output.")


def _capabilities_command(arguments: argparse.Namespace) -> int:
    print(json.dumps({"status": "COMPLETED", **detect_capabilities().as_dict()}, sort_keys=True))
    return 0


def _mock_discovery_command(arguments: argparse.Namespace) -> int:
    """Run only an explicit local fixture adapter; this does not make a web request."""
    try:
        fixture = json.loads(Path(arguments.mock_source).read_text(encoding="utf-8"))
        replies: dict[str, AdapterReply] = {}
        for key, raw in fixture.get("responses", {}).items():
            documents = tuple(SourceDocument(
                locator=str(item["locator"]), excerpt=str(item["excerpt"]),
                values=dict(item.get("values", {})), published_at=item.get("published_at"),
            ) for item in raw.get("documents", []))
            replies[key] = AdapterReply(SourceStatus(raw["status"]), documents, str(raw.get("diagnostic", "")))
        capability = str(fixture.get("capability", "web_search"))
        adapter = MockAdapter(str(fixture.get("adapter_id", "mock-source")), capability, replies)
        snapshot = detect_capabilities({f"OUTREACH_CAP_{capability.upper()}": "enabled"})
        registry = SourceRegistry(snapshot)
        registry.register(SourceRegistration(id=adapter.id, capability=capability, priority=1), adapter)
        result = discover_companies(arguments.query, SourceRunner(registry), EvidenceLedger())
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_MOCK_SOURCE", "message": str(error)}))
        return 2
    print(json.dumps({"status": result.status, "candidates": list(result.candidates), "diagnostic": result.diagnostic}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="outreach-skill", description="Evidence-first B2B outreach runtime")
    groups = parser.add_subparsers(dest="group", required=True)
    capability_group = groups.add_parser("capabilities", help="Inspect explicitly available host bridges")
    capability_actions = capability_group.add_subparsers(dest="action", required=True)
    inspect_capabilities = capability_actions.add_parser("inspect", help="Report conservative capability detection")
    inspect_capabilities.set_defaults(handler=_capabilities_command)
    csv_group = groups.add_parser("csv", help="CSV processing modes")
    csv_actions = csv_group.add_subparsers(dest="action", required=True)
    audit = csv_actions.add_parser("audit-and-correct", help="Audit, normalize, deduplicate, and report a CSV")
    _add_audit_arguments(audit)
    audit.set_defaults(handler=_audit_command)
    companies_group = groups.add_parser("companies", help="Company list modes")
    company_actions = companies_group.add_subparsers(dest="action", required=True)
    deduplicate = company_actions.add_parser("deduplicate", help="Run the deterministic CSV deduplication flow")
    _add_audit_arguments(deduplicate)
    deduplicate.set_defaults(handler=_audit_command)
    discover = company_actions.add_parser("discover", help="Discover candidates through an explicit fixture adapter")
    discover.add_argument("--query", required=True)
    discover.add_argument("--mock-source", required=True, help="Local synthetic adapter fixture; never a real web request.")
    discover.set_defaults(handler=_mock_discovery_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    return arguments.handler(arguments)
