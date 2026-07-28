"""Transparent, configuration-driven qualification scores."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScoreResult:
    score: float
    status: str
    reasons: tuple[str, ...]


def score_rules(values: dict[str, object], rules: list[dict[str, object]], hard_exclusions: list[dict[str, object]] | None = None) -> ScoreResult:
    """Score explicit rules; a hard exclusion always wins over positive weights."""
    for rule in hard_exclusions or []:
        if values.get(str(rule["field"])) == rule.get("value"):
            return ScoreResult(0.0, "DISQUALIFIED", (f"HARD_EXCLUSION:{rule['field']}",))
    total_weight = sum(float(rule.get("weight", 1)) for rule in rules)
    if not total_weight:
        return ScoreResult(0.0, "INSUFFICIENT_EVIDENCE", ("NO_SCORING_RULES",))
    achieved = 0.0
    reasons: list[str] = []
    for rule in rules:
        field, expected, weight = str(rule["field"]), rule.get("value"), float(rule.get("weight", 1))
        if values.get(field) == expected:
            achieved += weight
            reasons.append(f"MATCH:{field}")
        else:
            reasons.append(f"MISS:{field}")
    return ScoreResult(round(achieved / total_weight, 4), "ASSESSED", tuple(reasons))


def score_fit_and_trigger(values: dict[str, object], config: dict[str, object]) -> dict[str, ScoreResult]:
    """Keep fit and trigger rationales separate for review and prioritisation."""
    exclusions = list(config.get("hard_exclusions", []))
    fit = score_rules(values, list(config.get("fit_rules", [])), exclusions)
    trigger = score_rules(values, list(config.get("trigger_rules", [])), exclusions)
    fit_threshold = float(config.get("fit_threshold", 1.0))
    trigger_threshold = float(config.get("trigger_threshold", 1.0))
    if fit.status == "DISQUALIFIED" or trigger.status == "DISQUALIFIED":
        priority = ScoreResult(0.0, "DISQUALIFIED", ("HARD_EXCLUSION",))
    elif fit.score >= fit_threshold and trigger.score >= trigger_threshold:
        priority = ScoreResult(round((fit.score + trigger.score) / 2, 4), "HIGH", ("FIT_AND_TRIGGER_THRESHOLD_MET",))
    else:
        priority = ScoreResult(round((fit.score + trigger.score) / 2, 4), "REVIEW", ("FIT_OR_TRIGGER_THRESHOLD_NOT_MET",))
    return {
        "fit": fit,
        "trigger": trigger,
        "priority": priority,
    }
