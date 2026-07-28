"""Evidence-first discovery and enrichment with conservative fallback states."""

from __future__ import annotations

from dataclasses import dataclass

from .evidence import EvidenceLedger
from .sources import SourceDocument, SourceRunner, SourceStatus


DISCOVERY_CAPABILITY = "web_search"
STRATEGIES = ("identity", "qualification", "lpr", "email_discovery", "email_verification", "trigger")


@dataclass(frozen=True)
class DiscoveryResult:
    candidates: tuple[dict[str, object], ...]
    status: str
    diagnostic: str


def eligible_for_enrichment(record: dict[str, object]) -> bool:
    return record.get("dedupe_status") == "UNIQUE" and record.get("suppression_status") == "CLEAR"


def discover_companies(query: str, runner: SourceRunner, ledger: EvidenceLedger) -> DiscoveryResult:
    reply, adapter_id = runner.search_waterfall(DISCOVERY_CAPABILITY, query, {"strategy": "company_discovery"})
    if reply.status != SourceStatus.SUCCESS:
        return DiscoveryResult((), "NOT_VERIFIED", reply.diagnostic or reply.status.value)
    candidates: list[dict[str, object]] = []
    for position, document in enumerate(reply.documents, start=1):
        company = document.values.get("company_name")
        if not isinstance(company, str) or not company.strip():
            continue
        evidence = ledger.observe(subject_id=f"candidate_{position}", field_path="/company_name", value_snapshot=company,
                                  source_type="web-search", source_url=document.locator if document.locator.startswith("http") else None,
                                  source_id=document.locator if not document.locator.startswith("http") else None,
                                  excerpt=document.excerpt, adapter_id=adapter_id or "unknown", confidence=0.5,
                                  published_at=document.published_at)
        candidates.append({"company_name": company, "domain": document.values.get("domain"), "evidence_ids": [evidence.id], "status": "NOT_VERIFIED"})
    return DiscoveryResult(tuple(candidates), "COMPLETED" if candidates else "NOT_VERIFIED", "")


def enrich_record(record: dict[str, object], runner: SourceRunner, ledger: EvidenceLedger) -> dict[str, object]:
    """Run strategy waterfalls only after deterministic gate checks have passed."""
    if not eligible_for_enrichment(record):
        return {"status": "MANUAL_REVIEW", "reason": "DEDUPE_OR_SUPPRESSION_GATE", "strategies": {}}
    company = str(record.get("normalized_company_name") or record.get("company_name") or "")
    strategy_results: dict[str, str] = {}
    for strategy in STRATEGIES:
        reply, _ = runner.search_waterfall("web_search", company, {"strategy": strategy, "record_id": record.get("record_id")})
        strategy_results[strategy] = reply.status.value
    return {"status": "COMPLETED" if any(value == "SUCCESS" for value in strategy_results.values()) else "NOT_VERIFIED", "strategies": strategy_results}


def resolve_claim(documents: tuple[SourceDocument, ...], field: str, ledger: EvidenceLedger, subject_id: str, adapter_id: str) -> dict[str, object]:
    values = [document.values[field] for document in documents if document.values.get(field) not in (None, "")]
    unique = list(dict.fromkeys(values))
    if not unique:
        return {"value": None, "status": "NOT_VERIFIED", "confidence": 0.0, "evidence_ids": []}
    evidence_ids = [ledger.observe(subject_id=subject_id, field_path=f"/{field}", value_snapshot=value,
                                  source_type="adapter", source_url=document.locator if document.locator.startswith("http") else None,
                                  source_id=document.locator if not document.locator.startswith("http") else None,
                                  excerpt=document.excerpt, adapter_id=adapter_id, confidence=0.5).id
                    for document, value in ((item, item.values[field]) for item in documents if item.values.get(field) not in (None, ""))]
    if len(unique) > 1:
        return {"value": unique, "status": "CONFLICT", "confidence": 0.0, "evidence_ids": evidence_ids}
    return {"value": unique[0], "status": "CONFIRMED", "confidence": 0.5, "evidence_ids": evidence_ids}


def infer_email_pattern(first_name: str, last_name: str, domain: str) -> dict[str, object]:
    """Return a candidate only; pattern inference is never verification."""
    if not first_name.strip() or not last_name.strip() or not domain.strip():
        return {"value": None, "status": "UNKNOWN", "discovery_method": "PATTERN_INFERRED"}
    return {"value": f"{first_name.strip().casefold()}.{last_name.strip().casefold()}@{domain.strip().casefold()}",
            "status": "LIKELY", "discovery_method": "PATTERN_INFERRED"}


def select_lpr(candidates: list[dict[str, object]], *, allow_multiple_sends: bool = False) -> dict[str, object]:
    current = [item for item in candidates if item.get("current_company_relation_status") != "STALE"]
    ordered = sorted(current, key=lambda item: (int(item.get("candidate_rank", 9999)), str(item.get("full_name", ""))))
    if not ordered:
        status = "MANUAL_REVIEW" if candidates else "LPR_NOT_FOUND"
        return {"primary": None, "alternates": [], "send_candidates": [], "status": status}
    primary, alternates = ordered[0], ordered[1:]
    return {"primary": primary, "alternates": alternates, "send_candidates": ordered if allow_multiple_sends else [primary], "status": "LPR_PROBABLE"}
