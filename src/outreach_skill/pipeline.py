"""Checkpointed, no-send orchestration for the local evidence-first workflow."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .personalization import collect_candidates, generate_personalization, rank_candidates
from .profiles import prepare_icp, prepare_offer
from .run_config import RunConfigError, looks_like_run_config, resolve_run_config
from .safety import evaluate_send_ready
from .templates import SEQUENCE_COLUMNS, generate_sequence, standard_template, validate_template


class PipelineError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class PipelineResult:
    output_dir: Path | None
    report: dict[str, object]
    resumed: bool = False


def _read_config(path: Path) -> tuple[dict[str, object], str]:
    try:
        payload = path.read_bytes()
        value = json.loads(payload.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PipelineError("INVALID_PIPELINE_CONFIG", "Pipeline config must be readable UTF-8 JSON.") from error
    if not isinstance(value, dict):
        raise PipelineError("INVALID_PIPELINE_CONFIG", "Pipeline config must be a JSON object.")
    return value, hashlib.sha256(payload).hexdigest()


def dry_run(config_path: Path) -> PipelineResult:
    config, config_hash = _read_config(config_path)
    if looks_like_run_config(config):
        try:
            resolved = resolve_run_config(config, base_dir=config_path.parent)
        except RunConfigError as error:
            raise PipelineError(error.code, str(error)) from error
        campaign = {
            "mode": resolved.config["mode"],
            "target_verified_companies": resolved.config["target_verified_companies"],
            "initial_overfetch_ratio": resolved.config["initial_overfetch_ratio"],
            "country": resolved.config["country"],
            "company_language": resolved.config["company_language"],
            "email_language": resolved.config["email_language"],
            "report_language": resolved.config["report_language"],
            "segments": resolved.config["segments"],
        }
        return PipelineResult(None, {
            "status": "DRY_RUN", "config_sha256": config_hash, "campaign": campaign,
            "profiles": {"icp": {"id": resolved.icp["id"], "source": resolved.icp_source},
                         "offer": {"id": resolved.offer["id"], "source": resolved.offer_source}},
            "external_actions": [], "write_actions": [], "diagnostics": [],
        })
    record = config.get("record")
    facts = config.get("facts", [])
    diagnostics: list[str] = []
    if not isinstance(record, dict):
        diagnostics.append("MISSING_RECORD")
    elif record.get("dedupe_status") != "UNIQUE" or record.get("suppression_status") != "CLEAR":
        diagnostics.append("DEDUPE_OR_SUPPRESSION_GATE")
    if not isinstance(facts, list) or not facts:
        diagnostics.append("NO_PERSONALIZATION_FACTS")
    template = config.get("template", standard_template())
    if not isinstance(template, dict) or not validate_template(template).valid:
        diagnostics.append("TEMPLATE_INVALID")
    return PipelineResult(None, {"status": "DRY_RUN", "config_sha256": config_hash, "external_actions": [], "write_actions": [], "diagnostics": diagnostics})


def _safe_output(config_path: Path, output_dir: Path, output_root: Path | None) -> Path:
    input_path, output = config_path.resolve(), output_dir.resolve()
    root = (output_root or output.parent).resolve()
    if input_path.is_relative_to(output) or not output.is_relative_to(root):
        raise PipelineError("OUTPUT_PATH_DENIED", "Output directory is not safe for this pipeline run.")
    return output


def _atomic_write(path: Path, content: str) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
    os.replace(temporary, path)


def _csv_text(row: dict[str, object]) -> str:
    import io
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=SEQUENCE_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    writer.writerow(row)
    return output.getvalue()


def _review_csv_text(rows: list[dict[str, str]]) -> str:
    import io
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=("reason", "details"), extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def run_full(config_path: Path, output_dir: Path, output_root: Path | None = None) -> PipelineResult:
    config, config_hash = _read_config(config_path)
    if looks_like_run_config(config):
        try:
            resolve_run_config(config, base_dir=config_path.parent)
        except RunConfigError as error:
            raise PipelineError(error.code, str(error)) from error
        raise PipelineError("TARGET_LOOP_NOT_IMPLEMENTED", "RunConfig is valid, but iterative target execution is delivered in S11.")
    target = _safe_output(config_path, output_dir, output_root)
    run_id = f"pipeline_{uuid.uuid5(uuid.NAMESPACE_URL, config_hash)}"
    checkpoint = target / ".pipeline_checkpoint.json"
    report_path, sequence_path, review_path = target / "pipeline_report.json", target / "outreach_sequences.csv", target / "manual_review.csv"
    if checkpoint.is_file():
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        if saved.get("run_id") != run_id:
            raise PipelineError("OUTPUT_PATH_DENIED", "Output directory belongs to another pipeline config.")
        if report_path.is_file() and sequence_path.is_file() and review_path.is_file():
            return PipelineResult(target, json.loads(report_path.read_text(encoding="utf-8")), True)
    elif target.exists():
        raise PipelineError("OUTPUT_PATH_DENIED", "Output directory already exists without a compatible checkpoint.")
    target.mkdir(parents=True, exist_ok=True)
    review: list[dict[str, str]] = []
    icp = prepare_icp(dict(config.get("icp", {}))) if isinstance(config.get("icp", {}), dict) else prepare_icp({})
    offer = prepare_offer(dict(config.get("offer", {}))) if isinstance(config.get("offer", {}), dict) else prepare_offer({})
    record = config.get("record") if isinstance(config.get("record"), dict) else {}
    template = config.get("template") if isinstance(config.get("template"), dict) else standard_template()
    if icp.status != "READY":
        review.append({"reason": "ICP_NEEDS_INPUT", "details": " | ".join(icp.questions)})
    if offer.status != "READY":
        review.append({"reason": "OFFER_NEEDS_INPUT", "details": " | ".join(offer.questions)})
    if record.get("dedupe_status") != "UNIQUE" or record.get("suppression_status") != "CLEAR":
        review.append({"reason": "DEDUPE_OR_SUPPRESSION_GATE", "details": "Record is not eligible for enrichment."})
    eligible = not review
    facts = config.get("facts", []) if isinstance(config.get("facts", []), list) else []
    ranked = rank_candidates(collect_candidates(str(record.get("record_id", "record")), facts)) if eligible else ()
    personalization = generate_personalization(str(record.get("company_name", "")), ranked[0] if ranked else None, offer.value or {})
    if personalization["status"] != "VALID":
        review.append({"reason": "INSUFFICIENT_EVIDENCE", "details": "No eligible evidence-backed personalization."})
    sequence = generate_sequence(record, template, personalization) if eligible and personalization["status"] == "VALID" else {"qa_status": "QA_FAIL", "qa_findings": ["PREREQUISITE_GATE_FAILED"]}
    if sequence.get("qa_status") != "QA_PASS":
        review.append({"reason": "SEQUENCE_QA_FAILED", "details": " | ".join(sequence.get("qa_findings", []))})
    send_ready = evaluate_send_ready(record, personalization_status=str(personalization["status"]),
                                     template_valid=validate_template(template).valid,
                                     qa_status=str(sequence.get("qa_status")), blocking_review_items=len(review))
    report = {
        "run_id": run_id, "status": "COMPLETED" if not review else "COMPLETED_WITH_REVIEW", "config_sha256": config_hash,
        "started_at": datetime.now(timezone.utc).isoformat(), "external_actions": [], "sending": "DISABLED",
        "send_ready_status": send_ready.status, "send_ready_reasons": list(send_ready.reasons),
        "counts": {"review_items": len(review), "sequence_rows": 1 if sequence.get("qa_status") == "QA_PASS" else 0},
        "stages": {"icp": icp.status, "offer": offer.status, "personalization": personalization["status"], "sequence": sequence.get("qa_status")},
    }
    _atomic_write(report_path, json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    _atomic_write(sequence_path, _csv_text(sequence if sequence.get("qa_status") == "QA_PASS" else {}))
    _atomic_write(review_path, _review_csv_text(review))
    _atomic_write(checkpoint, json.dumps({"run_id": run_id, "config_sha256": config_hash}, sort_keys=True) + "\n")
    return PipelineResult(target, report)
