"""Conservative ICP and offer preparation from structured or recovered material."""

from __future__ import annotations

from dataclasses import dataclass


ICP_CRITICAL_FIELDS = ("name", "geography", "industries", "target_roles", "hard_exclusions")
OFFER_CRITICAL_FIELDS = ("name", "target_problem", "solution", "allowed_claims", "prohibited_claims", "cta_options", "limitations")


@dataclass(frozen=True)
class ProfileResult:
    status: str
    value: dict[str, object] | None
    questions: tuple[str, ...]


def _missing(value: dict[str, object], fields: tuple[str, ...], labels: dict[str, str]) -> tuple[str, ...]:
    return tuple(labels[field] for field in fields if not value.get(field))


def prepare_icp(value: dict[str, object]) -> ProfileResult:
    """Accept a recovered structured draft or ask only for blocking ICP details."""
    labels = {
        "name": "Как назвать ICP?", "geography": "Какие географии включить или исключить?",
        "industries": "Какие отрасли приоритетны, приемлемы и исключены?",
        "target_roles": "Какие роли ЛПР приоритетны?", "hard_exclusions": "Какие жёсткие исключения применить?",
    }
    missing = _missing(value, ICP_CRITICAL_FIELDS, labels)
    return ProfileResult("NEEDS_INPUT" if missing else "READY", None if missing else dict(value), missing)


def prepare_offer(value: dict[str, object]) -> ProfileResult:
    """Accept a recovered offer draft only when claim boundaries and CTA are explicit."""
    labels = {
        "name": "Как назвать оффер?", "target_problem": "Какую подтверждённую проблему решает оффер?",
        "solution": "Как сформулировать решение без неподтверждённых обещаний?",
        "allowed_claims": "Какие утверждения разрешены?", "prohibited_claims": "Какие утверждения запрещены?",
        "cta_options": "Какой низкопороговый CTA допустим?", "limitations": "Какие ограничения нужно явно сохранить?",
    }
    missing = _missing(value, OFFER_CRITICAL_FIELDS, labels)
    return ProfileResult("NEEDS_INPUT" if missing else "READY", None if missing else dict(value), missing)


def segment_key(company_type: str, lpr_role: str, trigger_type: str) -> str:
    """Make the segment relationship explicit rather than using a generic audience."""
    if not all(part.strip() for part in (company_type, lpr_role, trigger_type)):
        raise ValueError("Segment requires company type, LPR role, and trigger.")
    return "|".join(part.strip() for part in (company_type, lpr_role, trigger_type))
