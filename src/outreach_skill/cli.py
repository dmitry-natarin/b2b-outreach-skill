"""Command-line interface for deterministic local workflows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .csv_audit import CsvAuditError, audit_csv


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="outreach-skill", description="Evidence-first B2B outreach runtime")
    groups = parser.add_subparsers(dest="group", required=True)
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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    return arguments.handler(arguments)
