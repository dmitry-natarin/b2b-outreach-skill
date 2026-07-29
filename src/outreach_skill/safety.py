"""Central, conservative SEND_READY gate; it never sends anything."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re


@dataclass(frozen=True)
class SendReadyResult:
    status: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class VerificationGateResult:
    """Result of the only gate allowed to increase a campaign target count."""

    record_id: str
    checks: dict[str, str]
    eligible_for_target: bool
    reason_codes: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "record_id": self.record_id,
            "gate_version": "target-gate-1",
            "checks": self.checks,
            "eligible_for_target": self.eligible_for_target,
            "reason_codes": list(self.reason_codes),
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
        }


_MANUAL_VALUES = frozenset({"MANUAL_REVIEW", "CONFLICT", "INSUFFICIENT_EVIDENCE"})
_UNSAFE_EMAIL_VALUES = frozenset({"LIKELY", "CATCH_ALL", "UNKNOWN", "PROBABLE", "CONFLICT", "MANUAL_REVIEW", "INSUFFICIENT_EVIDENCE"})


def evaluate_target_gate(record: dict[str, object], *, country: str, company_language: str,
                         allowed_segments: tuple[str, ...]) -> VerificationGateResult:
    """Apply every mandatory target condition without inference or relaxation.

    Candidate records are intentionally flat at this orchestration boundary.  Adapters
    must normalize their evidence before submitting a record to this function.
    """
    def status(value: object, *, pass_when: bool, manual_when: bool = False) -> str:
        if manual_when or (isinstance(value, str) and value in _MANUAL_VALUES):
            return "MANUAL_REVIEW"
        return "PASS" if pass_when else "FAIL"

    evidence = record.get("evidence_ids")
    evidence_date = record.get("evidence_retrieved_at", record.get("retrieved_at"))
    evidence_ok = (isinstance(evidence, list) and bool(evidence)
                   and all(isinstance(item, str) and item for item in evidence)
                   and isinstance(evidence_date, str) and bool(evidence_date.strip()))
    segment = record.get("segment")
    segment_ok = isinstance(segment, str) and bool(segment) and (not allowed_segments or segment in allowed_segments)
    email_status = record.get("email_status")
    email_type = record.get("email_type", record.get("address_type"))
    company_identity = record.get("company_name", record.get("company_id"))
    website = record.get("website", record.get("domain"))
    lpr_name = record.get("lpr_name", record.get("person_name"))
    lpr_title = record.get("lpr_title", record.get("title"))
    email = record.get("email", record.get("email_address"))
    email_ok = isinstance(email, str) and bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email))
    checks = {
        "company": status(record.get("company_status"), pass_when=record.get("company_status") == "CONFIRMED" and isinstance(company_identity, str) and bool(company_identity.strip())),
        "website": status(record.get("website_status", record.get("domain_status")), pass_when=record.get("website_status", record.get("domain_status")) == "CONFIRMED" and isinstance(website, str) and bool(website.strip())),
        "country_language": status(record.get("country"), pass_when=record.get("country") == country and record.get("company_language") == company_language),
        "icp": status(record.get("icp_status", record.get("qualification_status")), pass_when=record.get("icp_status", record.get("qualification_status")) in {"CONFIRMED", "QUALIFIED"}),
        "segment": status(segment, pass_when=segment_ok),
        "lpr": status(record.get("lpr_status"), pass_when=record.get("lpr_status") == "LPR_VERIFIED" and isinstance(lpr_name, str) and bool(lpr_name.strip()) and isinstance(lpr_title, str) and bool(lpr_title.strip())),
        "personal_email": status(email_status, pass_when=email_status == "VERIFIED" and email_type == "PERSONAL_BUSINESS" and email_ok, manual_when=isinstance(email_status, str) and email_status in _UNSAFE_EMAIL_VALUES and email_status in _MANUAL_VALUES),
        "evidence": status(record.get("evidence_status"), pass_when=evidence_ok and record.get("evidence_status", "CONFIRMED") == "CONFIRMED"),
        "personalization": status(record.get("personalization_status"), pass_when=record.get("personalization_status") == "VALID"),
        "qa": status(record.get("qa_status"), pass_when=record.get("qa_status") == "QA_PASS"),
        "suppression": status(record.get("suppression_status"), pass_when=record.get("suppression_status") == "CLEAR"),
    }
    if record.get("hard_exclusion"):
        checks["icp"] = "FAIL"
    if record.get("blocking_review_items", 0):
        checks["qa"] = "MANUAL_REVIEW"
    reasons = tuple(f"{name.upper()}_{value}" for name, value in checks.items() if value != "PASS")
    return VerificationGateResult(str(record.get("record_id", "unknown")), checks, not reasons, reasons)


def evaluate_send_ready(record: dict[str, object], *, personalization_status: str, template_valid: bool,
                        qa_status: str, blocking_review_items: int = 0) -> SendReadyResult:
    if record.get("suppression_status") == "MATCHED":
        return SendReadyResult("SUPPRESSED", ("SUPPRESSION_MATCH",))
    checks = (
        (record.get("company_status") == "CONFIRMED", "COMPANY_NOT_CONFIRMED"),
        (record.get("domain_status") == "CONFIRMED", "DOMAIN_NOT_CONFIRMED"),
        (not bool(record.get("hard_exclusion")), "HARD_EXCLUSION"),
        (record.get("suppression_status") == "CLEAR", "SUPPRESSION_NOT_CLEAR"),
        (record.get("lpr_status") == "LPR_VERIFIED", "LPR_NOT_VERIFIED"),
        (record.get("email_status") == "VERIFIED", "EMAIL_NOT_VERIFIED"),
        (personalization_status == "VALID", "PERSONALIZATION_INVALID"),
        (template_valid, "TEMPLATE_INVALID"),
        (qa_status == "QA_PASS", "SEQUENCE_QA_NOT_PASSED"),
        (blocking_review_items == 0, "BLOCKING_REVIEW_ITEMS"),
    )
    reasons = tuple(reason for passed, reason in checks if not passed)
    return SendReadyResult("SEND_READY" if not reasons else "NOT_SEND_READY", reasons)
