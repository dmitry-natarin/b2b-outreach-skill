"""Deterministic, evidence-preserving CSV audit and deduplication."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .normalizers import (
    clean_text,
    email_syntax_status,
    normalize_company_name,
    normalize_domain,
    normalize_email,
    normalize_person_name,
    normalize_title,
    normalize_url,
)
from .suppression import SuppressionList, empty_suppression, suppression_match


CONTRACT_VERSION = "1.0.0-draft"
CHECKPOINT_NAME = ".outreach_checkpoint.json"
AUDIT_FIELDS = (
    "record_id", "field", "original_value", "corrected_value", "status", "reason",
    "source_evidence", "confidence", "requires_manual_review",
)
MANUAL_FIELDS = (
    "record_id", "field", "original_value", "candidate_value", "status", "reason",
    "source_evidence", "confidence", "requires_manual_review",
)
HEADER_ALIASES = {
    "company_name": ("company_name", "company", "name", "legal_name", "brand_name"),
    "domain": ("domain", "website_domain", "company_domain"),
    "website": ("website", "website_url", "url", "company_url"),
    "email": ("email", "email_address", "work_email", "contact_email"),
    "email_status": ("email_status", "verification_status"),
    "lpr_name": ("lpr_name", "contact_name", "person_name", "full_name"),
    "lpr_title": ("lpr_title", "contact_title", "title", "job_title"),
}
ALLOWED_EMAIL_STATUSES = {"VERIFIED", "LIKELY", "CATCH_ALL", "UNKNOWN", "INVALID", "CONFLICT"}


class CsvAuditError(ValueError):
    """A structured, safe-to-display error from CSV audit."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class CsvTable:
    headers: tuple[str, ...]
    rows: tuple[dict[str, str], ...]
    delimiter: str
    sha256: str


@dataclass(frozen=True)
class AuditResult:
    output_dir: Path
    corrected_master: Path
    verification_report: Path
    manual_review: Path
    checkpoint: Path
    resumed: bool


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _normalized_header(value: str) -> str:
    return clean_text(value).casefold().replace(" ", "_").replace("-", "_")


def _detect_delimiter(text: str) -> str:
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    if not first_line:
        raise CsvAuditError("EMPTY_CSV", "CSV input has no header row.")
    candidates = (",", ";", "\t", "|")
    counts = {delimiter: first_line.count(delimiter) for delimiter in candidates}
    best = max(candidates, key=lambda delimiter: (counts[delimiter], -candidates.index(delimiter)))
    return best if counts[best] else ","


def read_csv(path: Path) -> CsvTable:
    """Read UTF-8/BOM CSV with deterministic delimiter detection and strict shape checks."""
    try:
        payload = path.read_bytes()
    except OSError as error:
        raise CsvAuditError("INVALID_INPUT", "CSV input cannot be read.") from error
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise CsvAuditError("INVALID_INPUT", "CSV must use UTF-8 encoding.") from error
    delimiter = _detect_delimiter(text)
    try:
        parsed = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    except csv.Error as error:
        raise CsvAuditError("INVALID_INPUT", "CSV structure is malformed.") from error
    if not parsed or not any(cell.strip() for cell in parsed[0]):
        raise CsvAuditError("EMPTY_CSV", "CSV input has no header row.")
    headers = tuple(clean_text(header) for header in parsed[0])
    if any(not header for header in headers) or len({_normalized_header(header) for header in headers}) != len(headers):
        raise CsvAuditError("SCHEMA_VIOLATION", "CSV headers are empty or ambiguous.")
    rows: list[dict[str, str]] = []
    for row_number, values in enumerate(parsed[1:], start=2):
        if len(values) > len(headers):
            raise CsvAuditError("SCHEMA_VIOLATION", f"CSV row {row_number} has extra columns.")
        padded = values + [""] * (len(headers) - len(values))
        rows.append(dict(zip(headers, padded, strict=True)))
    return CsvTable(headers, tuple(rows), delimiter, _sha256_bytes(payload))


def _alias_lookup(headers: Iterable[str]) -> dict[str, str]:
    normalized_to_original = {_normalized_header(header): header for header in headers}
    result: dict[str, str] = {}
    for canonical, aliases in HEADER_ALIASES.items():
        matches = [normalized_to_original[alias] for alias in aliases if alias in normalized_to_original]
        if len(matches) > 1:
            raise CsvAuditError("SCHEMA_VIOLATION", f"CSV has ambiguous columns for {canonical}.")
        if matches:
            result[canonical] = matches[0]
    return result


def _value(row: dict[str, str], aliases: dict[str, str], name: str) -> str:
    return row.get(aliases[name], "") if name in aliases else ""


def _record_id(input_hash: str, row_number: int, company: str, email: str) -> str:
    key = f"{input_hash}:{row_number}:{normalize_company_name(company)}:{normalize_email(email)}"
    return f"record_{uuid.uuid5(uuid.NAMESPACE_URL, key)}"


def _audit_finding(
    record_id: str,
    field: str,
    original: str,
    corrected: str,
    status: str,
    reason: str,
    input_hash: str,
    requires_manual_review: bool,
) -> dict[str, str]:
    return {
        "record_id": record_id,
        "field": field,
        "original_value": original,
        "corrected_value": corrected,
        "status": status,
        "reason": reason,
        "source_evidence": f"input_sha256:{input_hash}",
        "confidence": "1.0",
        "requires_manual_review": str(requires_manual_review).lower(),
    }


def _manual_from_finding(finding: dict[str, str]) -> dict[str, str]:
    return {
        "record_id": finding["record_id"],
        "field": finding["field"],
        "original_value": finding["original_value"],
        "candidate_value": finding["corrected_value"],
        "status": finding["status"],
        "reason": finding["reason"],
        "source_evidence": finding["source_evidence"],
        "confidence": finding["confidence"],
        "requires_manual_review": finding["requires_manual_review"],
    }


def _normalized_record(row: dict[str, str], aliases: dict[str, str], input_hash: str, row_number: int) -> dict[str, str]:
    company = _value(row, aliases, "company_name")
    website = _value(row, aliases, "website")
    domain = _value(row, aliases, "domain") or normalize_domain(website)
    email = _value(row, aliases, "email")
    source_status = clean_text(_value(row, aliases, "email_status")).upper()
    email_status = source_status if source_status in ALLOWED_EMAIL_STATUSES else email_syntax_status(email)
    return {
        "record_id": _record_id(input_hash, row_number, company, email),
        "company_name": company,
        "domain": domain,
        "website": website,
        "email": email,
        "lpr_name": _value(row, aliases, "lpr_name"),
        "lpr_title": _value(row, aliases, "lpr_title"),
        "normalized_company_name": normalize_company_name(company),
        "normalized_domain": normalize_domain(domain),
        "normalized_website_url": normalize_url(website),
        "normalized_email": normalize_email(email),
        "normalized_lpr_name": normalize_person_name(_value(row, aliases, "lpr_name")),
        "normalized_lpr_title": normalize_title(_value(row, aliases, "lpr_title")),
        "email_status": email_status,
        "source_row": str(row_number),
    }


def _format_findings(record: dict[str, str], input_hash: str) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    pairs = (
        ("company_name", "normalized_company_name"),
        ("domain", "normalized_domain"),
        ("website", "normalized_website_url"),
        ("email", "normalized_email"),
        ("lpr_name", "normalized_lpr_name"),
        ("lpr_title", "normalized_lpr_title"),
    )
    for field, normalized_field in pairs:
        original = record[field]
        corrected = record[normalized_field]
        if not clean_text(original):
            findings.append(_audit_finding(record["record_id"], field, original, corrected, "NOT_APPLICABLE", "EMPTY_VALUE", input_hash, field in {"company_name", "email"}))
        elif field == "email" and record["email_status"] == "INVALID":
            findings.append(_audit_finding(record["record_id"], field, original, "", "NOT_VERIFIED", "INVALID_EMAIL_SYNTAX", input_hash, True))
        elif corrected and corrected != original:
            findings.append(_audit_finding(record["record_id"], field, original, corrected, "CORRECTED", "NORMALIZED_FORMAT", input_hash, False))
        else:
            findings.append(_audit_finding(record["record_id"], field, original, corrected, "NOT_APPLICABLE", "NO_FORMAT_CORRECTION", input_hash, False))
    if record["email_status"] in {"UNKNOWN", "CATCH_ALL", "LIKELY", "CONFLICT"}:
        findings.append(_audit_finding(record["record_id"], "email_status", record["email_status"], record["email_status"], "NOT_VERIFIED", f"EMAIL_{record['email_status']}", input_hash, True))
    return findings


def _deduplicate(records: list[dict[str, str]], input_hash: str) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    kept: list[dict[str, str]] = []
    findings: list[dict[str, str]] = []
    manual: list[dict[str, str]] = []
    full_keys: dict[tuple[str, str], dict[str, str]] = {}
    domains: dict[str, dict[str, str]] = {}
    names: dict[str, dict[str, str]] = {}
    emails: dict[str, dict[str, str]] = {}
    for record in records:
        domain, email, name = record["normalized_domain"], record["normalized_email"], record["normalized_company_name"]
        full_key = (domain, email) if domain and email else None
        if full_key and full_key in full_keys:
            canonical = full_keys[full_key]
            record["dedupe_status"] = "DUPLICATE_OF"
            record["dedupe_reference_id"] = canonical["record_id"]
            finding = _audit_finding(record["record_id"], "record_id", record["record_id"], canonical["record_id"], "CORRECTED", "EXACT_DUPLICATE", input_hash, False)
            findings.append(finding)
            continue
        record["dedupe_status"] = "UNIQUE"
        record["dedupe_reference_id"] = ""
        if domain and domain in domains and domains[domain]["normalized_email"] != email:
            finding = _audit_finding(record["record_id"], "domain", record["domain"], domain, "CONFLICT", "SAME_DOMAIN_DIFFERENT_EMAIL", input_hash, True)
            findings.append(finding)
            manual.append(_manual_from_finding(finding))
        if name and name in names and names[name]["normalized_domain"] != domain:
            finding = _audit_finding(record["record_id"], "company_name", record["company_name"], name, "CONFLICT", "SAME_BRAND_DIFFERENT_DOMAIN", input_hash, True)
            findings.append(finding)
            manual.append(_manual_from_finding(finding))
        if email and email in emails and emails[email]["normalized_domain"] != domain:
            finding = _audit_finding(record["record_id"], "email", record["email"], email, "CONFLICT", "SAME_EMAIL_DIFFERENT_DOMAIN", input_hash, True)
            findings.append(finding)
            manual.append(_manual_from_finding(finding))
        kept.append(record)
        if full_key:
            full_keys[full_key] = record
        if domain:
            domains.setdefault(domain, record)
        if name:
            names.setdefault(name, record)
        if email:
            emails.setdefault(email, record)
    return kept, findings, manual


def load_suppression(path: Path | None) -> SuppressionList:
    if path is None:
        return empty_suppression()
    table = read_csv(path)
    aliases = _alias_lookup(table.headers)
    emails, domains, companies = set(), set(), set()
    for row in table.rows:
        if "email" in aliases and (value := normalize_email(row.get(aliases["email"], ""))):
            emails.add(value)
        if "domain" in aliases and (value := normalize_domain(row.get(aliases["domain"], ""))):
            domains.add(value)
        if "company_name" in aliases and (value := normalize_company_name(row.get(aliases["company_name"], ""))):
            companies.add(value)
    return SuppressionList(frozenset(emails), frozenset(domains), frozenset(companies), table.sha256)


def _atomic_csv_write(path: Path, fieldnames: Iterable[str], rows: Iterable[dict[str, str]]) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def _atomic_json_write(path: Path, content: dict[str, object]) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(content, handle, ensure_ascii=False, sort_keys=True, indent=2)
        handle.write("\n")
    os.replace(temporary, path)


def _safe_output_dir(input_path: Path, output_dir: Path, output_root: Path | None) -> Path:
    resolved_input = input_path.resolve()
    resolved_output = output_dir.resolve()
    root = (output_root or output_dir.parent).resolve()
    if resolved_output == resolved_input or resolved_input.is_relative_to(resolved_output):
        raise CsvAuditError("OUTPUT_PATH_DENIED", "Output directory cannot contain the input file.")
    if not resolved_output.is_relative_to(root):
        raise CsvAuditError("OUTPUT_PATH_DENIED", "Output directory is outside the approved output root.")
    return resolved_output


def audit_csv(input_path: Path, output_dir: Path, suppression_path: Path | None = None, output_root: Path | None = None) -> AuditResult:
    """Audit a CSV without mutating it and write deterministic result files."""
    table = read_csv(input_path)
    suppression = load_suppression(suppression_path)
    target = _safe_output_dir(input_path, output_dir, output_root)
    checkpoint_path = target / CHECKPOINT_NAME
    run_key = f"{table.sha256}:{suppression.source_hash}:{CONTRACT_VERSION}"
    run_id = f"run_{uuid.uuid5(uuid.NAMESPACE_URL, run_key)}"
    expected = {
        "corrected_master": target / "corrected_master.csv",
        "verification_report": target / "verification_report.csv",
        "manual_review": target / "manual_review.csv",
    }
    if checkpoint_path.is_file():
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if checkpoint.get("run_id") != run_id:
            raise CsvAuditError("OUTPUT_PATH_DENIED", "Output directory belongs to a different audit run.")
        if all(path.is_file() for path in expected.values()):
            return AuditResult(target, expected["corrected_master"], expected["verification_report"], expected["manual_review"], checkpoint_path, True)
    elif target.exists():
        raise CsvAuditError("OUTPUT_PATH_DENIED", "Output directory already exists without a compatible checkpoint.")
    target.mkdir(parents=True, exist_ok=True)
    aliases = _alias_lookup(table.headers)
    normalized = [_normalized_record(row, aliases, table.sha256, row_number) for row_number, row in enumerate(table.rows, start=2)]
    findings = [finding for record in normalized for finding in _format_findings(record, table.sha256)]
    manual = [_manual_from_finding(finding) for finding in findings if finding["requires_manual_review"] == "true"]
    candidates: list[dict[str, str]] = []
    for record in normalized:
        suppression_status, reason = suppression_match(record, suppression)
        record["suppression_status"] = suppression_status
        if suppression_status == "MATCHED":
            findings.append(_audit_finding(record["record_id"], "suppression", "", "", "NOT_APPLICABLE", reason, table.sha256, False))
            continue
        if suppression_status == "NOT_CHECKED":
            finding = _audit_finding(record["record_id"], "suppression", "", "", "NOT_VERIFIED", reason, table.sha256, True)
            findings.append(finding)
            manual.append(_manual_from_finding(finding))
        candidates.append(record)
    master, dedupe_findings, dedupe_manual = _deduplicate(candidates, table.sha256)
    findings.extend(dedupe_findings)
    manual.extend(dedupe_manual)
    output_fields = list(table.headers) + [
        "record_id", "normalized_company_name", "normalized_domain", "normalized_website_url",
        "normalized_email", "normalized_lpr_name", "normalized_lpr_title", "email_status",
        "dedupe_status", "dedupe_reference_id", "suppression_status", "manual_review_reasons",
    ]
    source_by_record = {record["record_id"]: row for record, row in zip(normalized, table.rows, strict=True)}
    output_rows: list[dict[str, str]] = []
    manual_reasons: dict[str, list[str]] = {}
    for item in manual:
        manual_reasons.setdefault(item["record_id"], []).append(item["reason"])
    for record in master:
        row = dict(source_by_record[record["record_id"]])
        row.update(record)
        row["manual_review_reasons"] = json.dumps(sorted(set(manual_reasons.get(record["record_id"], []))), ensure_ascii=False)
        output_rows.append(row)
    _atomic_csv_write(expected["corrected_master"], output_fields, output_rows)
    _atomic_csv_write(expected["verification_report"], AUDIT_FIELDS, findings)
    _atomic_csv_write(expected["manual_review"], MANUAL_FIELDS, manual)
    _atomic_json_write(checkpoint_path, {
        "contract_version": CONTRACT_VERSION,
        "input_sha256": table.sha256,
        "suppression_sha256": suppression.source_hash or None,
        "run_id": run_id,
        "row_count": len(table.rows),
        "master_count": len(master),
        "finding_count": len(findings),
        "manual_review_count": len(manual),
        "outputs": {name: path.name for name, path in expected.items()},
    })
    return AuditResult(target, expected["corrected_master"], expected["verification_report"], expected["manual_review"], checkpoint_path, False)
