"""Evidence ledger for every observed enrichment fact."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import uuid


@dataclass(frozen=True)
class EvidenceRecord:
    id: str
    subject_id: str
    field_path: str
    value_snapshot: object
    source_type: str
    source_url: str | None
    source_id: str | None
    evidence_excerpt: str
    published_at: str | None
    retrieved_at: str
    confidence: float
    verification_status: str
    adapter_id: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class EvidenceLedger:
    def __init__(self) -> None:
        self._records: list[EvidenceRecord] = []

    def observe(self, *, subject_id: str, field_path: str, value_snapshot: object, source_type: str,
                source_url: str | None, source_id: str | None, excerpt: str, adapter_id: str,
                confidence: float = 0.5, published_at: str | None = None,
                verification_status: str = "OBSERVED", retrieved_at: str | None = None) -> EvidenceRecord:
        if not source_url and not source_id:
            raise ValueError("Evidence requires source_url or source_id.")
        if not excerpt.strip():
            raise ValueError("Evidence requires a non-empty excerpt.")
        if not field_path.startswith("/"):
            raise ValueError("Evidence field_path must start with '/'.")
        if not 0 <= confidence <= 1:
            raise ValueError("Evidence confidence must be between 0 and 1.")
        moment = retrieved_at or datetime.now(timezone.utc).isoformat()
        stable = f"{subject_id}|{field_path}|{value_snapshot!r}|{source_url}|{source_id}|{adapter_id}|{moment}"
        record = EvidenceRecord(f"evidence_{uuid.uuid5(uuid.NAMESPACE_URL, stable)}", subject_id, field_path,
                                value_snapshot, source_type, source_url, source_id, excerpt, published_at,
                                moment, confidence, verification_status, adapter_id)
        self._records.append(record)
        return record

    def records(self) -> tuple[EvidenceRecord, ...]:
        return tuple(self._records)
