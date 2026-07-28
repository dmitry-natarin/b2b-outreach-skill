"""Non-interactive campaign configuration with explicit defaults and profile resolution."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any


class RunConfigError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


MODES = frozenset({
    "FULL_PIPELINE", "CSV_AUDIT_AND_CORRECT", "COMPANIES_DISCOVER", "COMPANIES_DEDUPLICATE",
    "CONTACTS_ENRICH", "PERSONALIZATION_GENERATE", "SEQUENCE_GENERATE", "DRY_RUN",
})
PROFILE_FILES = {
    "icp-polza-agency-default": ("icp", "polza-agency-icp.json"),
    "offer-polza-agency-default": ("offer", "polza-agency-offer.json"),
}
RUN_CONFIG_FIELDS = frozenset({
    "schema_version", "id", "mode", "target_verified_companies", "initial_overfetch_ratio",
    "country", "company_language", "email_language", "report_language", "segments", "sources",
    "icp", "offer", "input_csv", "suppression_list", "templates", "stop_limits", "output", "dry_run",
    "candidate_batches",
})
RUN_CONFIG_REQUIRED_FIELDS = RUN_CONFIG_FIELDS.difference({"candidate_batches"})
LANGUAGE = re.compile(r"^[a-z]{2}(?:-[A-Z]{2})?$")
COUNTRY = re.compile(r"^[A-Z]{2}$")


@dataclass(frozen=True)
class ResolvedRunConfig:
    config: dict[str, object]
    icp: dict[str, object]
    offer: dict[str, object]
    icp_source: str
    offer_source: str


def default_run_config() -> dict[str, object]:
    """Return a complete, explicit and schema-valid default campaign config."""
    return {
        "schema_version": "1.1.0-draft",
        "id": "run-config-defaults-001",
        "mode": "FULL_PIPELINE",
        "target_verified_companies": 50,
        "initial_overfetch_ratio": 1.2,
        "country": "RU",
        "company_language": "ru",
        "email_language": "ru",
        "report_language": "ru",
        "segments": [],
        "sources": {"mode": "AUTOMATIC", "adapter_ids": []},
        "icp": {"mode": "BUILTIN", "profile_id": "icp-polza-agency-default", "path": None},
        "offer": {"mode": "BUILTIN", "profile_id": "offer-polza-agency-default", "path": None},
        "input_csv": None,
        "suppression_list": "builtin://empty-suppression",
        "templates": {"mode": "STANDARD", "template_id": "template-standard-review-1", "path": None},
        "stop_limits": {"max_iterations": None, "max_candidates_considered": None, "max_source_calls": None},
        "output": {"root": "./outputs", "format": "CSV"},
        "candidate_batches": [],
        "dry_run": False,
    }


def is_run_config(value: object) -> bool:
    return isinstance(value, dict) and RUN_CONFIG_REQUIRED_FIELDS.issubset(value)


def looks_like_run_config(value: object) -> bool:
    return isinstance(value, dict) and bool({"target_verified_companies", "initial_overfetch_ratio", "sources"}.intersection(value))


def _is_positive_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _require(value: dict[str, object], field: str, predicate: bool, message: str) -> None:
    if not predicate:
        raise RunConfigError("INVALID_RUN_CONFIG", f"{field}: {message}")


def _validate_profile_selection(selection: object, kind: str) -> None:
    _require({}, kind, isinstance(selection, dict), "must be an object")
    assert isinstance(selection, dict)
    mode = selection.get("mode")
    _require(selection, kind, mode in {"BUILTIN", "UPLOADED"}, "mode must be BUILTIN or UPLOADED")
    if mode == "BUILTIN":
        profile_id = selection.get("profile_id")
        expected = "icp" if kind == "icp" else "offer"
        _require(selection, kind, isinstance(profile_id, str) and PROFILE_FILES.get(profile_id, (None,))[0] == expected,
                 "references an unavailable builtin profile")
    if mode == "UPLOADED":
        _require(selection, kind, isinstance(selection.get("path"), str) and bool(str(selection["path"]).strip()),
                 "UPLOADED mode requires a path")


def validate_run_config(value: object) -> dict[str, object]:
    """Validate all configuration before a source call or user-output write."""
    if not isinstance(value, dict):
        raise RunConfigError("INVALID_RUN_CONFIG", "RunConfig must be a JSON object.")
    missing = RUN_CONFIG_REQUIRED_FIELDS.difference(value)
    extra = set(value).difference(RUN_CONFIG_FIELDS)
    if missing or extra:
        detail = []
        if missing:
            detail.append(f"missing: {', '.join(sorted(missing))}")
        if extra:
            detail.append(f"unexpected: {', '.join(sorted(extra))}")
        raise RunConfigError("INVALID_RUN_CONFIG", "; ".join(detail))
    config = copy.deepcopy(value)
    config.setdefault("candidate_batches", [])
    _require(config, "schema_version", isinstance(config["schema_version"], str) and bool(config["schema_version"]), "must be a string")
    _require(config, "id", isinstance(config["id"], str) and len(config["id"]) >= 3, "must be at least 3 characters")
    _require(config, "mode", config["mode"] in MODES, "is unsupported")
    _require(config, "target_verified_companies", _is_positive_integer(config["target_verified_companies"]), "must be a positive integer")
    ratio = config["initial_overfetch_ratio"]
    _require(config, "initial_overfetch_ratio", isinstance(ratio, (int, float)) and not isinstance(ratio, bool) and ratio >= 1,
             "must be a number >= 1")
    _require(config, "country", isinstance(config["country"], str) and bool(COUNTRY.fullmatch(config["country"])), "must be ISO alpha-2 uppercase")
    for field in ("company_language", "email_language", "report_language"):
        _require(config, field, isinstance(config[field], str) and bool(LANGUAGE.fullmatch(config[field])), "must be a language code")
    _require(config, "segments", isinstance(config["segments"], list) and all(isinstance(item, str) and item.strip() for item in config["segments"]),
             "must be an array of non-empty strings")
    sources = config["sources"]
    _require(config, "sources", isinstance(sources, dict) and set(sources) == {"mode", "adapter_ids"}, "must contain mode and adapter_ids")
    assert isinstance(sources, dict)
    _require(sources, "sources.mode", sources["mode"] in {"AUTOMATIC", "EXPLICIT"}, "must be AUTOMATIC or EXPLICIT")
    _require(sources, "sources.adapter_ids", isinstance(sources["adapter_ids"], list) and all(isinstance(item, str) and item for item in sources["adapter_ids"]),
             "must be an array of adapter IDs")
    _validate_profile_selection(config["icp"], "icp")
    _validate_profile_selection(config["offer"], "offer")
    for field in ("input_csv", "suppression_list"):
        _require(config, field, config[field] is None or isinstance(config[field], str), "must be a string or null")
    templates = config["templates"]
    _require(config, "templates", isinstance(templates, dict) and set(templates) == {"mode", "template_id", "path"}, "must contain mode, template_id and path")
    assert isinstance(templates, dict)
    _require(templates, "templates.mode", templates["mode"] in {"STANDARD", "UPLOADED", "CUSTOM"}, "is unsupported")
    if templates["mode"] in {"UPLOADED", "CUSTOM"}:
        _require(templates, "templates.path", isinstance(templates["path"], str) and bool(templates["path"].strip()), "is required")
    limits = config["stop_limits"]
    _require(config, "stop_limits", isinstance(limits, dict) and set(limits) == {"max_iterations", "max_candidates_considered", "max_source_calls"}, "has invalid fields")
    assert isinstance(limits, dict)
    for field, limit in limits.items():
        _require(limits, f"stop_limits.{field}", limit is None or _is_positive_integer(limit), "must be null or a positive integer")
    output = config["output"]
    _require(config, "output", isinstance(output, dict) and set(output) == {"root", "format"}, "must contain root and format")
    assert isinstance(output, dict)
    _require(output, "output.root", isinstance(output["root"], str) and bool(output["root"].strip()), "must be a non-empty path")
    _require(output, "output.format", output["format"] in {"CSV", "XLSX"}, "must be CSV or XLSX")
    _require(config, "dry_run", isinstance(config["dry_run"], bool), "must be boolean")
    batches = config["candidate_batches"]
    _require(config, "candidate_batches", isinstance(batches, list) and all(isinstance(batch, list) and all(isinstance(record, dict) for record in batch) for batch in batches),
             "must be an array of candidate-record batches")
    return config


def _profile_errors(kind: str, profile: object) -> tuple[str, ...]:
    if not isinstance(profile, dict):
        return ("profile is not an object",)
    common = {"schema_version", "id", "created_at", "updated_at", "version", "name", "status"}
    required = common | ({"geography", "industries", "company_size", "business_models", "sales_models", "firmographic_criteria", "technographic_criteria", "behavioral_criteria", "target_roles", "fallback_roles", "required_signals", "positive_triggers", "hard_exclusions", "scoring", "source_material_ids"} if kind == "icp" else {"target_problem", "solution", "expected_outcomes", "differentiators", "evidence_cases", "allowed_claims", "prohibited_claims", "cta_options", "limitations", "target_segments"})
    missing = sorted(required.difference(profile))
    errors = [f"missing {field}" for field in missing]
    if profile.get("status") != "VALID":
        errors.append("status is not VALID")
    if not isinstance(profile.get("id"), str) or not profile.get("id"):
        errors.append("id is invalid")
    if kind == "icp" and not isinstance(profile.get("target_roles"), list):
        errors.append("target_roles is invalid")
    if kind == "offer" and not isinstance(profile.get("allowed_claims"), list):
        errors.append("allowed_claims is invalid")
    return tuple(errors)


def _load_builtin(profile_id: str, kind: str) -> dict[str, object]:
    registered_kind, filename = PROFILE_FILES[profile_id]
    if registered_kind != kind:
        raise RunConfigError("INVALID_RUN_CONFIG", f"Builtin {profile_id} is not a {kind} profile.")
    try:
        profile = json.loads(files("outreach_skill").joinpath("data", filename).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as error:
        raise RunConfigError("CONFIG_NEEDS_INPUT", f"Builtin {kind} profile is unavailable.") from error
    errors = _profile_errors(kind, profile)
    if errors:
        raise RunConfigError("CONFIG_NEEDS_INPUT", f"Builtin {kind} profile is invalid: {'; '.join(errors)}")
    return profile


def _load_uploaded(selection: dict[str, object], kind: str, base_dir: Path) -> dict[str, object]:
    path = (base_dir / str(selection["path"])).resolve()
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunConfigError("CONFIG_NEEDS_INPUT", f"Uploaded {kind} profile cannot be read.") from error
    errors = _profile_errors(kind, profile)
    if errors:
        raise RunConfigError("CONFIG_NEEDS_INPUT", f"Uploaded {kind} profile is invalid: {'; '.join(errors)}")
    return profile


def resolve_run_config(value: object, *, base_dir: Path) -> ResolvedRunConfig:
    config = validate_run_config(value)
    selections = {"icp": config["icp"], "offer": config["offer"]}
    resolved: dict[str, dict[str, object]] = {}
    sources: dict[str, str] = {}
    for kind, raw_selection in selections.items():
        assert isinstance(raw_selection, dict)
        if raw_selection["mode"] == "UPLOADED":
            resolved[kind] = _load_uploaded(raw_selection, kind, base_dir)
            sources[kind] = "UPLOADED"
        else:
            resolved[kind] = _load_builtin(str(raw_selection["profile_id"]), kind)
            sources[kind] = "BUILTIN"
    return ResolvedRunConfig(config, resolved["icp"], resolved["offer"], sources["icp"], sources["offer"])


def load_run_config(path: Path) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunConfigError("INVALID_RUN_CONFIG", "RunConfig must be readable UTF-8 JSON.") from error
    return validate_run_config(value)
