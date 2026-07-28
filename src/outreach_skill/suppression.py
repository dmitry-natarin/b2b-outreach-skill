"""Suppression-list loading and matching."""

from __future__ import annotations

from dataclasses import dataclass

from .normalizers import normalize_company_name, normalize_domain, normalize_email


@dataclass(frozen=True)
class SuppressionList:
    emails: frozenset[str]
    domains: frozenset[str]
    companies: frozenset[str]
    source_hash: str


def empty_suppression() -> SuppressionList:
    return SuppressionList(frozenset(), frozenset(), frozenset(), "")


def suppression_match(record: dict[str, str], suppression: SuppressionList) -> tuple[str, str]:
    """Return a status and non-sensitive match category."""
    if not suppression.source_hash:
        return "NOT_CHECKED", "SUPPRESSION_NOT_CHECKED"
    if normalize_email(record.get("email", "")) in suppression.emails:
        return "MATCHED", "SUPPRESSED_EMAIL"
    if normalize_domain(record.get("domain", "")) in suppression.domains:
        return "MATCHED", "SUPPRESSED_DOMAIN"
    if normalize_company_name(record.get("company_name", "")) in suppression.companies:
        return "MATCHED", "SUPPRESSED_COMPANY"
    return "CLEAR", ""
