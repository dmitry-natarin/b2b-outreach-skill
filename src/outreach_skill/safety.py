"""Central, conservative SEND_READY gate; it never sends anything."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SendReadyResult:
    status: str
    reasons: tuple[str, ...]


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
