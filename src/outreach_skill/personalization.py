"""Rank and generate bounded personalization from evidence-backed facts only."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Iterable


ALLOWED_PERSONALIZATION_TYPES = {
    "NEWS", "PRODUCT_LAUNCH", "MARKET_EXPANSION", "HIRING_GROWTH", "SALES_GROWTH",
    "COMPANY_CASE", "PARTNERSHIP", "LPR_PUBLICATION", "TECHNOLOGY", "POSITIONING",
}


@dataclass(frozen=True)
class PersonalizationCandidate:
    id: str
    company_id: str
    type: str
    fact: str
    evidence_id: str
    source_url: str | None
    source_id: str | None
    retrieved_at: str
    published_at: str | None
    scores: dict[str, float]
    rank: int = 0
    selection_status: str = "CANDIDATE"
    reason: str = ""

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _age_days(value: str | None, now: datetime) -> float | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return max(0.0, (now - parsed).total_seconds() / 86400)


def _score(fact: dict[str, object], now: datetime, max_age_days: int) -> dict[str, float]:
    age = _age_days(str(fact.get("published_at") or fact.get("retrieved_at") or ""), now)
    freshness = 0.0 if age is None else max(0.0, round(1 - age / max_age_days, 4))
    return {
        "freshness": freshness,
        "specificity": float(fact.get("specificity", 0)),
        "offer_relevance": float(fact.get("offer_relevance", 0)),
        "source_reliability": float(fact.get("source_reliability", 0)),
        "confidence": float(fact.get("confidence", 0)),
    }


def collect_candidates(company_id: str, facts: Iterable[dict[str, object]], *, now: datetime | None = None,
                       max_age_days: int = 180) -> tuple[PersonalizationCandidate, ...]:
    """Accept only explicit facts with source locator, evidence ID, and retrieval time."""
    now = now or datetime.now(timezone.utc)
    output: list[PersonalizationCandidate] = []
    for number, fact in enumerate(facts, start=1):
        kind = str(fact.get("type", ""))
        text = str(fact.get("fact", "")).strip()
        evidence_id = str(fact.get("evidence_id", "")).strip()
        locator = fact.get("source_url") or fact.get("source_id")
        retrieved_at = str(fact.get("retrieved_at", "")).strip()
        if fact.get("verification_status") in {"CONFLICTING", "INVALID_SOURCE"}:
            continue
        if kind not in ALLOWED_PERSONALIZATION_TYPES or not text or not evidence_id or not locator or not retrieved_at:
            continue
        scores = _score(fact, now, max_age_days)
        if scores["freshness"] == 0 or min(scores.values()) < 0 or max(scores.values()) > 1:
            continue
        total = round(sum(scores.values()) / len(scores), 4)
        scores["total"] = total
        output.append(PersonalizationCandidate(
            id=f"pc_{company_id}_{number}", company_id=company_id, type=kind, fact=text,
            evidence_id=evidence_id, source_url=str(fact["source_url"]) if fact.get("source_url") else None,
            source_id=str(fact["source_id"]) if fact.get("source_id") else None, retrieved_at=retrieved_at,
            published_at=str(fact["published_at"]) if fact.get("published_at") else None, scores=scores,
        ))
    return tuple(output)


def rank_candidates(candidates: Iterable[PersonalizationCandidate]) -> tuple[PersonalizationCandidate, ...]:
    """Select one best candidate and at most three evidence-preserving alternatives."""
    ordered = sorted(candidates, key=lambda item: (-item.scores["total"], item.id))[:4]
    ranked: list[PersonalizationCandidate] = []
    for index, candidate in enumerate(ordered, start=1):
        status = "SELECTED" if index == 1 else "ALTERNATE"
        reason = f"RANK_{index}: total={candidate.scores['total']:.4f}; evidence={candidate.evidence_id}"
        ranked.append(PersonalizationCandidate(**{**candidate.as_dict(), "rank": index, "selection_status": status, "reason": reason}))
    return tuple(ranked)


def generate_personalization(company_name: str, candidate: PersonalizationCandidate | None,
                             offer: dict[str, object]) -> dict[str, object]:
    """Generate one bounded sentence without turning the observed fact into a diagnosis."""
    if candidate is None or candidate.selection_status not in {"SELECTED", "CANDIDATE"}:
        return {"status": "INSUFFICIENT_EVIDENCE", "text": "", "evidence_ids": []}
    solution = offer.get("solution") if isinstance(offer, dict) else None
    if not isinstance(solution, dict) or solution.get("status") != "CONFIRMED" or not solution.get("value"):
        return {"status": "INSUFFICIENT_EVIDENCE", "text": "", "evidence_ids": []}
    text = f"Вижу, что {company_name}: {candidate.fact} {solution['value']}"
    return {
        "status": "VALID", "text": text, "type": candidate.type,
        "evidence_ids": [candidate.evidence_id], "retrieved_at": candidate.retrieved_at,
        "source_url": candidate.source_url, "source_id": candidate.source_id,
    }
