"""Checkpointed, no-send orchestration for the local evidence-first workflow."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .personalization import collect_candidates, generate_personalization, rank_candidates
from .profiles import prepare_icp, prepare_offer
from .reporting import write_target_export
from .run_config import RunConfigError, looks_like_run_config, resolve_run_config
from .safety import evaluate_send_ready, evaluate_target_gate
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


def _jsonl_text(rows: list[dict[str, object]]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)


def _target_batch_size(deficit: int, ratio: float, observed_yield: float | None = None) -> int:
    """Plan a non-decreasing overfetch batch, compensating observed attrition."""
    baseline = math.ceil(deficit * ratio)
    if observed_yield is None or observed_yield <= 0:
        return baseline
    return max(baseline, math.ceil(deficit / observed_yield))


def _candidate_key(record: dict[str, object]) -> str:
    for field in ("company_id", "domain", "website", "record_id"):
        value = record.get(field)
        if isinstance(value, str) and value.strip():
            return f"{field}:{value.strip().lower()}"
    return ""


def _target_review_rows(record: dict[str, object], reasons: tuple[str, ...]) -> list[dict[str, str]]:
    if not any(reason.endswith("MANUAL_REVIEW") for reason in reasons):
        return []
    return [{"reason": "VERIFICATION_MANUAL_REVIEW", "details": f"{record.get('record_id', 'unknown')}: {' | '.join(reasons)}"}]


def _run_target_loop(config_path: Path, output_dir: Path, output_root: Path | None, *,
                     config_hash: str, resolved_config: dict[str, object]) -> PipelineResult:
    target = _safe_output(config_path, output_dir, output_root)
    run_id = f"target_{uuid.uuid5(uuid.NAMESPACE_URL, config_hash)}"
    checkpoint_path = target / ".target_checkpoint.json"
    report_path = target / "pipeline_report.json"
    progress_path = target / "target_progress.json"
    iterations_path = target / "iteration_results.jsonl"
    gates_path = target / "verification_gate_results.jsonl"
    accepted_path = target / "verified_target_records.jsonl"
    review_path = target / "manual_review.csv"
    if checkpoint_path.is_file():
        saved = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if saved.get("run_id") != run_id:
            raise PipelineError("OUTPUT_PATH_DENIED", "Output directory belongs to another pipeline config.")
        if report_path.is_file():
            return PipelineResult(target, json.loads(report_path.read_text(encoding="utf-8")), True)
    elif target.exists():
        raise PipelineError("OUTPUT_PATH_DENIED", "Output directory already exists without a compatible checkpoint.")
    target.mkdir(parents=True, exist_ok=True)

    candidate_batches = resolved_config.get("candidate_batches", [])
    assert isinstance(candidate_batches, list)
    campaign_target = int(resolved_config["target_verified_companies"])
    ratio = float(resolved_config["initial_overfetch_ratio"])
    limits = resolved_config["stop_limits"]
    assert isinstance(limits, dict)
    max_iterations = limits["max_iterations"]
    max_candidates = limits["max_candidates_considered"]
    allowed_segments = tuple(str(value) for value in resolved_config["segments"])
    first_target = _target_batch_size(campaign_target, ratio)
    seen: set[str] = set()
    accepted: list[str] = []
    accepted_records: list[dict[str, object]] = []
    gates: list[dict[str, object]] = []
    iterations: list[dict[str, object]] = []
    review_rows: list[dict[str, str]] = []
    candidates_considered = 0
    stop_reason: str | None = None
    observed_yield: float | None = None

    for batch_index, raw_batch in enumerate(candidate_batches, start=1):
        if len(accepted) >= campaign_target:
            break
        if max_iterations is not None and batch_index > max_iterations:
            stop_reason = "STOP_LIMIT_REACHED"
            break
        started = datetime.now(timezone.utc).isoformat()
        planned = first_target if batch_index == 1 else _target_batch_size(campaign_target - len(accepted), ratio, observed_yield)
        batch = raw_batch if isinstance(raw_batch, list) else []
        deduped: list[dict[str, object]] = []
        duplicate_count = 0
        for raw_record in batch:
            if not isinstance(raw_record, dict):
                continue
            key = _candidate_key(raw_record)
            if not key or key in seen:
                duplicate_count += 1
                continue
            seen.add(key)
            deduped.append(raw_record)
        if max_candidates is not None:
            remaining_capacity = max_candidates - candidates_considered
            if remaining_capacity <= 0:
                stop_reason = "STOP_LIMIT_REACHED"
                break
            deduped = deduped[:remaining_capacity]
        verified_added = 0
        for record in deduped:
            gate = evaluate_target_gate(record, country=str(resolved_config["country"]),
                                        company_language=str(resolved_config["company_language"]),
                                        allowed_segments=allowed_segments)
            gate_value = gate.as_dict()
            gates.append(gate_value)
            candidates_considered += 1
            if gate.eligible_for_target:
                accepted.append(gate.record_id)
                accepted_records.append(record)
                verified_added += 1
            else:
                review_rows.extend(_target_review_rows(record, gate.reason_codes))
        yield_value = verified_added / len(deduped) if deduped else 0.0
        observed_yield = yield_value if observed_yield is None else (len(accepted) / candidates_considered if candidates_considered else 0.0)
        deficit = max(0, campaign_target - len(accepted))
        exhausted = [] if batch_index < len(candidate_batches) else ["candidate_batches"]
        iteration_stop = "TARGET_REACHED" if deficit == 0 else ("STOP_LIMIT_REACHED" if max_candidates is not None and candidates_considered >= max_candidates else None)
        iterations.append({
            "run_id": run_id, "iteration_index": batch_index, "planned_candidates": planned,
            "discovered_candidates": len(batch), "new_candidates_after_deduplication": len(deduped),
            "candidates_considered": len(deduped), "duplicate_candidates": duplicate_count,
            "verified_added": verified_added, "verified_total": len(accepted), "deficit_after_iteration": deficit,
            "yield": yield_value, "strategies_used": ["candidate_batches"], "exhausted_strategies": exhausted,
            "stop_reason": iteration_stop, "status": "COMPLETED" if verified_added else "COMPLETED_NO_PROGRESS",
            "started_at": started, "completed_at": datetime.now(timezone.utc).isoformat(),
        })
        _atomic_write(iterations_path, _jsonl_text(iterations))
        _atomic_write(gates_path, _jsonl_text(gates))
        _atomic_write(accepted_path, _jsonl_text(accepted_records))
        _atomic_write(checkpoint_path, json.dumps({"run_id": run_id, "config_sha256": config_hash, "iterations_completed": batch_index}, sort_keys=True) + "\n")
        if deficit == 0:
            stop_reason = "TARGET_REACHED"
            break
        if iteration_stop == "STOP_LIMIT_REACHED":
            stop_reason = iteration_stop
            break

    deficit = max(0, campaign_target - len(accepted))
    if deficit and stop_reason is None:
        stop_reason = "STRATEGIES_EXHAUSTED" if candidate_batches else "CAPABILITY_UNAVAILABLE"
    status = "TARGET_REACHED" if not deficit else "TARGET_NOT_REACHED"
    progress = {
        "run_id": run_id, "target_verified_companies": campaign_target, "initial_candidate_target": first_target,
        "verified_count": len(accepted), "deficit": deficit, "candidates_considered": candidates_considered,
        "iterations_completed": len(iterations), "status": status, "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    report = {
        "run_id": run_id, "status": status, "config_sha256": config_hash, "started_at": iterations[0]["started_at"] if iterations else datetime.now(timezone.utc).isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(), "external_actions": [], "sending": "DISABLED",
        "target_progress": progress, "counts": {"verified_companies": len(accepted), "candidate_count": candidates_considered,
        "rejected_count": candidates_considered - len(accepted) - len(review_rows), "manual_review_count": len(review_rows)},
        "stop_reason": stop_reason, "reasons": [] if not deficit else [stop_reason],
    }
    export = write_target_export(target, accepted_records, str(resolved_config["output"]["format"]))
    report["user_export"] = export.name
    _atomic_write(progress_path, json.dumps(progress, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    _atomic_write(review_path, _review_csv_text(review_rows))
    _atomic_write(report_path, json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    _atomic_write(checkpoint_path, json.dumps({"run_id": run_id, "config_sha256": config_hash, "completed": True}, sort_keys=True) + "\n")
    return PipelineResult(target, report)


def run_full(config_path: Path, output_dir: Path, output_root: Path | None = None) -> PipelineResult:
    config, config_hash = _read_config(config_path)
    if looks_like_run_config(config):
        try:
            resolved = resolve_run_config(config, base_dir=config_path.parent)
        except RunConfigError as error:
            raise PipelineError(error.code, str(error)) from error
        return _run_target_loop(config_path, output_dir, output_root, config_hash=config_hash, resolved_config=resolved.config)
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
