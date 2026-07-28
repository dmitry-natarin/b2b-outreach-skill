"""Validated templates and three-email sequence construction without sending."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable


PERSONALIZATION_VARIABLE = "{{персонализация}}"
SEQUENCE_COLUMNS = (
    "record_id", "company_name", "lpr_name", "template_id", "personalization_type",
    "email_1_subject", "email_1_body", "email_2_delay_days", "email_2_subject", "email_2_body",
    "email_3_delay_days", "email_3_subject", "email_3_body", "qa_status",
)


@dataclass(frozen=True)
class TemplateValidation:
    valid: bool
    findings: tuple[str, ...]


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+[\w'-]*\b", text, flags=re.UNICODE))


def validate_template(template: dict[str, object]) -> TemplateValidation:
    findings: list[str] = []
    emails = template.get("emails")
    if not isinstance(emails, list) or len(emails) != 3:
        return TemplateValidation(False, ("REQUIRES_EXACTLY_THREE_EMAILS",))
    expected_delays = (0, 3, 5)
    for index, (email, delay) in enumerate(zip(emails, expected_delays, strict=True), start=1):
        if not isinstance(email, dict) or email.get("delay_days") != delay:
            findings.append(f"EMAIL_{index}_INVALID_DELAY")
            continue
        if email.get("position") != index:
            findings.append(f"EMAIL_{index}_INVALID_POSITION")
        subject, body = str(email.get("subject_template", "")), str(email.get("body_template", ""))
        if not subject.strip() or not body.strip():
            findings.append(f"EMAIL_{index}_MISSING_CONTENT")
        if _word_count(body) > 120:
            findings.append(f"EMAIL_{index}_OVER_120_WORDS")
        if "!!" in body or re.search(r"\b[A-ZА-ЯЁ]{5,}\b", body):
            findings.append(f"EMAIL_{index}_AGGRESSIVE_STYLE")
        if not str(email.get("cta_type", "")).strip():
            findings.append(f"EMAIL_{index}_MISSING_CTA")
    first, second, third = emails
    if PERSONALIZATION_VARIABLE not in str(first.get("body_template", "")):
        findings.append("EMAIL_1_MISSING_LITERAL_PERSONALIZATION_VARIABLE")
    if PERSONALIZATION_VARIABLE not in template.get("required_variables", []):
        findings.append("TEMPLATE_MISSING_REQUIRED_PERSONALIZATION_VARIABLE")
    if str(first.get("body_template", "")).strip() == str(second.get("body_template", "")).strip():
        findings.append("FOLLOW_UP_REPEATS_EMAIL_1")
    if str(second.get("angle", "")).strip() == str(first.get("angle", "")).strip():
        findings.append("EMAIL_2_REQUIRES_DIFFERENT_ANGLE")
    if not bool(third.get("soft_close")):
        findings.append("EMAIL_3_REQUIRES_SOFT_CLOSE")
    if not template.get("allowed_segment_rules") or not template.get("allowed_personalization_types"):
        findings.append("TEMPLATE_REQUIRES_SEGMENT_AND_PERSONALIZATION_SCOPE")
    return TemplateValidation(not findings, tuple(findings))


def standard_template() -> dict[str, object]:
    return {
        "schema_version": "1.0.0-draft", "id": "template-standard-review-1", "created_at": "2026-07-29T00:00:00Z", "updated_at": "2026-07-29T00:00:00Z",
        "version": 1, "name": "Evidence-backed workflow review", "language": "ru", "allowed_segment_rules": ["*"],
        "allowed_personalization_types": ["NEWS", "PRODUCT_LAUNCH", "MARKET_EXPANSION", "HIRING_GROWTH", "SALES_GROWTH", "PARTNERSHIP", "TECHNOLOGY", "POSITIONING"],
        "required_variables": [PERSONALIZATION_VARIABLE], "allowed_claim_ids": [], "status": "VALID", "validation_findings": [],
        "emails": [
            {"position": 1, "delay_days": 0, "subject_template": "Идея для {{company_name}}", "body_template": "Здравствуйте, {{lpr_name}}. " + PERSONALIZATION_VARIABLE + " Могу кратко показать формат проверяемого обзора процесса. Подойдёт ответом «да»?", "angle": "observed_fact", "cta_type": "reply", "soft_close": False},
            {"position": 2, "delay_days": 3, "subject_template": "Короткий пример подхода", "body_template": "Здравствуйте, {{lpr_name}}. Второе сообщение — о том, как фиксировать источники и спорные данные до решения. Отправить короткий чек-лист?", "angle": "method", "cta_type": "checklist", "soft_close": False},
            {"position": 3, "delay_days": 5, "subject_template": "Закрою тему", "body_template": "Здравствуйте, {{lpr_name}}. Если эта тема сейчас не в приоритете, я закрою диалог. Оставить материалы на будущее?", "angle": "soft_close", "cta_type": "materials", "soft_close": True},
        ],
    }


class TemplateRegistry:
    def __init__(self, templates: Iterable[dict[str, object]] = ()) -> None:
        self._templates: dict[str, dict[str, object]] = {}
        for template in templates:
            self.add(template)

    def add(self, template: dict[str, object]) -> TemplateValidation:
        report = validate_template(template)
        if report.valid:
            self._templates[str(template["id"])] = dict(template)
        return report

    def get(self, template_id: str) -> dict[str, object] | None:
        value = self._templates.get(template_id)
        return dict(value) if value else None

    def list(self) -> tuple[str, ...]:
        return tuple(sorted(self._templates))


def create_template(requirements: dict[str, object]) -> tuple[dict[str, object] | None, TemplateValidation]:
    """Create only from complete user-provided email text; never invent a case or claim."""
    template = dict(requirements)
    report = validate_template(template)
    return (template if report.valid else None), report


def generate_sequence(record: dict[str, object], template: dict[str, object], personalization: dict[str, object]) -> dict[str, object]:
    """Produce CSV-ready sequence content while leaving the standard literal variable intact."""
    report = validate_template(template)
    if not report.valid or personalization.get("status") != "VALID":
        return {"qa_status": "QA_FAIL", "qa_findings": list(report.findings) or ["PERSONALIZATION_INVALID"]}
    emails = template["emails"]
    row = {
        "record_id": record.get("record_id", ""), "company_name": record.get("company_name", ""),
        "lpr_name": record.get("lpr_name", ""), "template_id": template["id"],
        "personalization_type": personalization.get("type", ""), "email_1_subject": emails[0]["subject_template"],
        "email_1_body": emails[0]["body_template"], "email_2_delay_days": emails[1]["delay_days"],
        "email_2_subject": emails[1]["subject_template"], "email_2_body": emails[1]["body_template"],
        "email_3_delay_days": emails[2]["delay_days"], "email_3_subject": emails[2]["subject_template"],
        "email_3_body": emails[2]["body_template"], "qa_status": "QA_PASS",
    }
    return row
