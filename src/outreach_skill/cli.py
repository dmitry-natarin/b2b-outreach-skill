"""Command-line interface for deterministic local workflows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .capabilities import detect_capabilities
from .csv_audit import CsvAuditError, audit_csv
from .enrichment import discover_companies, enrich_record
from .evidence import EvidenceLedger
from .intake import DEFAULTS_REPLY, startup_intake
from .personalization import collect_candidates, generate_personalization, rank_candidates
from .profiles import prepare_icp, prepare_offer
from .pipeline import PipelineError, dry_run, run_full
from .run_config import RunConfigError, default_run_config, load_run_config, resolve_run_config
from .sources import AdapterReply, MockAdapter, SourceDocument, SourceRegistration, SourceRegistry, SourceRunner, SourceStatus
from .templates import create_template, generate_sequence, standard_template, validate_template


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


def _run_config_defaults_command(arguments: argparse.Namespace) -> int:
    print(json.dumps({"status": "COMPLETED", "reply_phrase": DEFAULTS_REPLY, "run_config": default_run_config()}, ensure_ascii=False))
    return 0


def _run_config_intake_command(arguments: argparse.Namespace) -> int:
    known: dict[str, object] = {}
    if arguments.known:
        try:
            loaded = _load_json(arguments.known)
            if not isinstance(loaded, dict):
                raise ValueError("Known values must be a JSON object.")
            known = loaded
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print(json.dumps({"status": "FAILED", "code": "INVALID_INTAKE_CONTEXT", "message": str(error)}))
            return 2
    print(json.dumps({"status": "INTAKE_REQUIRED", "prompt": startup_intake(known)}, ensure_ascii=False))
    return 0


def _run_config_validate_command(arguments: argparse.Namespace) -> int:
    path = Path(arguments.config)
    try:
        config = load_run_config(path)
        resolved = resolve_run_config(config, base_dir=path.parent)
    except RunConfigError as error:
        print(json.dumps({"status": "FAILED", "code": error.code, "message": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "VALID", "run_config": resolved.config,
                      "profiles": {"icp": {"id": resolved.icp["id"], "source": resolved.icp_source},
                                   "offer": {"id": resolved.offer["id"], "source": resolved.offer_source}}}, ensure_ascii=False))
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


def _load_json(path: str) -> object:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _personalization_rank_command(arguments: argparse.Namespace) -> int:
    try:
        facts = _load_json(arguments.facts)
        if not isinstance(facts, list):
            raise ValueError("Facts input must be a JSON array.")
        collected = collect_candidates(arguments.company_id, facts)
        candidates = collected if arguments.action == "collect" else rank_candidates(collected)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_PERSONALIZATION_INPUT", "message": str(error)}))
        return 2
    if not candidates:
        print(json.dumps({"status": "INSUFFICIENT_EVIDENCE", "candidates": []}))
        return 0
    print(json.dumps({"status": "COMPLETED", "candidates": [candidate.as_dict() for candidate in candidates]}, ensure_ascii=False))
    return 0


def _personalization_generate_command(arguments: argparse.Namespace) -> int:
    try:
        facts = _load_json(arguments.facts)
        offer = dict(_load_json(arguments.offer))
        if not isinstance(facts, list):
            raise ValueError("Facts input must be a JSON array.")
        ranked = rank_candidates(collect_candidates(arguments.company_id, facts))
        result = generate_personalization(arguments.company_name, ranked[0] if ranked else None, offer)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_PERSONALIZATION_INPUT", "message": str(error)}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "VALID" else 2


def _templates_command(arguments: argparse.Namespace) -> int:
    if arguments.action == "list":
        template = standard_template()
        print(json.dumps({"status": "COMPLETED", "templates": [{"id": template["id"], "name": template["name"]}]}, ensure_ascii=False))
        return 0
    try:
        template = dict(_load_json(arguments.input))
        report = create_template(template)[1] if arguments.action == "create" else validate_template(template)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_TEMPLATE_INPUT", "message": str(error)}))
        return 2
    print(json.dumps({"status": "VALID" if report.valid else "TEMPLATE_INVALID", "template": template if report.valid else None, "findings": list(report.findings)}, ensure_ascii=False))
    return 0 if report.valid else 2


def _contacts_enrich_command(arguments: argparse.Namespace) -> int:
    try:
        record = dict(_load_json(arguments.input))
        registry = SourceRegistry(detect_capabilities({}))
        result = enrich_record(record, SourceRunner(registry), EvidenceLedger())
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_CONTACT_INPUT", "message": str(error)}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _sequence_generate_command(arguments: argparse.Namespace) -> int:
    try:
        record = dict(_load_json(arguments.record))
        template = dict(_load_json(arguments.template))
        personalization = dict(_load_json(arguments.personalization))
        result = generate_sequence(record, template, personalization)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_SEQUENCE_INPUT", "message": str(error)}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("qa_status") == "QA_PASS" else 2


def _profile_check_command(arguments: argparse.Namespace) -> int:
    try:
        value = dict(_load_json(arguments.input))
        result = prepare_icp(value) if arguments.profile == "icp" else prepare_offer(value)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAILED", "code": "INVALID_PROFILE_INPUT", "message": str(error)}))
        return 2
    print(json.dumps({"status": result.status, "value": result.value, "questions": list(result.questions)}, ensure_ascii=False))
    return 0


def _pipeline_full_command(arguments: argparse.Namespace) -> int:
    try:
        result = run_full(Path(arguments.config), Path(arguments.output), Path(arguments.output_root) if arguments.output_root else None)
    except PipelineError as error:
        print(json.dumps({"status": "FAILED", "code": error.code, "message": str(error)}))
        return 2
    print(json.dumps({"status": result.report["status"], "resumed": result.resumed, "output": str(result.output_dir), "report": result.report}, ensure_ascii=False))
    return 0


def _dry_run_command(arguments: argparse.Namespace) -> int:
    try:
        result = dry_run(Path(arguments.config))
    except PipelineError as error:
        print(json.dumps({"status": "FAILED", "code": error.code, "message": str(error)}))
        return 2
    print(json.dumps(result.report, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="outreach-skill", description="Evidence-first B2B outreach runtime")
    groups = parser.add_subparsers(dest="group", required=True)
    run_config_group = groups.add_parser("run-config", help="Generate, validate, or request one complete campaign RunConfig")
    run_config_actions = run_config_group.add_subparsers(dest="action", required=True)
    defaults = run_config_actions.add_parser("defaults", help="Print the complete default RunConfig")
    defaults.set_defaults(handler=_run_config_defaults_command)
    intake = run_config_actions.add_parser("intake", help="Print one consolidated agent-facing intake block")
    intake.add_argument("--known", help="Optional JSON object with values already supplied by the user")
    intake.set_defaults(handler=_run_config_intake_command)
    validate_run_config = run_config_actions.add_parser("validate", help="Validate a RunConfig and resolve its profiles without external actions")
    validate_run_config.add_argument("--config", required=True)
    validate_run_config.set_defaults(handler=_run_config_validate_command)
    capability_group = groups.add_parser("capabilities", help="Inspect explicitly available host bridges")
    capability_actions = capability_group.add_subparsers(dest="action", required=True)
    inspect_capabilities = capability_actions.add_parser("inspect", help="Report conservative capability detection")
    inspect_capabilities.set_defaults(handler=_capabilities_command)
    for profile in ("icp", "offer"):
        profile_group = groups.add_parser(profile, help=f"{profile.upper()} preparation modes")
        profile_actions = profile_group.add_subparsers(dest="action", required=True)
        for action in ("use", "create", "update", "check"):
            check = profile_actions.add_parser(action, help="Validate a recovered draft and return only critical missing questions")
            check.add_argument("--input", required=True)
            check.set_defaults(handler=_profile_check_command, profile=profile)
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
    personalization_group = groups.add_parser("personalization", help="Evidence-first personalization modes")
    personalization_actions = personalization_group.add_subparsers(dest="action", required=True)
    for action in ("collect", "rank"):
        rank = personalization_actions.add_parser(action, help="Collect or rank JSON facts that already carry evidence")
        rank.add_argument("--company-id", required=True)
        rank.add_argument("--facts", required=True)
        rank.set_defaults(handler=_personalization_rank_command)
    personalization_generate = personalization_actions.add_parser("generate", help="Generate from ranked evidence and a confirmed offer")
    personalization_generate.add_argument("--company-id", required=True)
    personalization_generate.add_argument("--company-name", required=True)
    personalization_generate.add_argument("--facts", required=True)
    personalization_generate.add_argument("--offer", required=True)
    personalization_generate.set_defaults(handler=_personalization_generate_command)
    templates_group = groups.add_parser("templates", help="Template validation modes")
    template_actions = templates_group.add_subparsers(dest="action", required=True)
    list_templates = template_actions.add_parser("list", help="List bundled templates")
    list_templates.set_defaults(handler=_templates_command)
    for action in ("load", "create", "validate"):
        validate = template_actions.add_parser(action, help="Load, create, or validate a three-email JSON template")
        validate.add_argument("--input", required=True)
        validate.set_defaults(handler=_templates_command)
    contacts_group = groups.add_parser("contacts", help="Contact enrichment modes")
    contact_actions = contacts_group.add_subparsers(dest="action", required=True)
    contacts_enrich = contact_actions.add_parser("enrich", help="Run safe enrichment gates; unavailable sources stay NOT_VERIFIED")
    contacts_enrich.add_argument("--input", required=True)
    contacts_enrich.set_defaults(handler=_contacts_enrich_command)
    sequence_group = groups.add_parser("sequence", help="Three-email sequence modes")
    sequence_actions = sequence_group.add_subparsers(dest="action", required=True)
    generate = sequence_actions.add_parser("generate", help="Generate a CSV-ready sequence from JSON inputs")
    generate.add_argument("--record", required=True)
    generate.add_argument("--template", required=True)
    generate.add_argument("--personalization", required=True)
    generate.set_defaults(handler=_sequence_generate_command)
    pipeline_group = groups.add_parser("pipeline", help="Checkpointed local pipeline modes")
    pipeline_actions = pipeline_group.add_subparsers(dest="action", required=True)
    full = pipeline_actions.add_parser("full", help="Run the no-send pipeline from one JSON config")
    full.add_argument("--config", required=True)
    full.add_argument("--output", required=True)
    full.add_argument("--output-root")
    full.set_defaults(handler=_pipeline_full_command)
    dry = groups.add_parser("dry-run", help="Plan a pipeline without writes or external actions")
    dry.add_argument("--config", required=True)
    dry.set_defaults(handler=_dry_run_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    return arguments.handler(arguments)
