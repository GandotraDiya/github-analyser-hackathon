"""Assemble the public evaluation block from a finished metric run."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.evaluation.categories import CATEGORIES
from app.evaluation.checks import build_category_results
from app.evaluation.claims import verify_claims
from app.evaluation.logic import evaluate_logic
from app.evaluation.scoring import score_profile
from app.evaluation.signals import collect_signals


def profile_hash(profile: dict[str, Any]) -> str:
    blob = json.dumps(profile, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def merge_profile_context(submission_context: dict[str, Any], profile: dict[str, Any] | None) -> dict[str, Any]:
    """Give solution_fit the hackathon brief without dropping an existing paragraph."""
    context = dict(submission_context or {})
    if not profile or "problem_alignment" not in (profile.get("categories") or []):
        return context
    parts: list[str] = []
    existing = (context.get("provided_context") or "").strip()
    if existing:
        parts.append(existing)
    theme = (profile.get("theme") or "").strip()
    problem = (profile.get("problem_statement") or "").strip()
    features = [str(item).strip() for item in (profile.get("expected_features") or []) if str(item).strip()]
    claims = [str(item).strip() for item in (profile.get("claims") or []) if str(item).strip()]
    if theme:
        parts.append(f"Hackathon theme: {theme}")
    if problem:
        parts.append(f"Problem statement: {problem}")
    if features:
        parts.append("Expected features: " + "; ".join(features))
    if claims:
        parts.append("Submitted claims: " + "; ".join(claims))
    merged = "\n".join(parts).strip()
    if merged:
        context["provided_context"] = merged
    return context


def build_evaluation_report(
    metrics: dict[str, Any],
    profile: dict[str, Any],
    *,
    commit_sha: str | None = None,
) -> dict[str, Any]:
    categories = build_category_results(metrics, profile)
    logic = evaluate_logic(
        profile.get("logic"),
        {key: value.get("status", "not_verifiable") for key, value in categories.items()},
        selected=list(profile.get("categories") or []),
        mandatory_categories=list(profile.get("mandatory_categories") or []),
    )
    scoring = score_profile(categories, profile)
    claims = verify_claims(profile.get("claims"), categories)
    overall = _overall(logic["status"], scoring)
    digest = profile_hash(profile)
    return {
        "profile": {
            "id": profile.get("id") or "custom",
            "version": int(profile.get("version") or 1),
            "hash": digest,
            "commit_sha": commit_sha,
        },
        "overall_status": overall,
        "categories": categories,
        "logical_evaluation": {
            "status": logic["status"],
            "result": logic["result"],
            "mandatory_categories": logic["mandatory_categories"],
            "expression": logic["expression"],
        },
        "claims_verification": claims,
        "signals": collect_signals(metrics),
        "scoring": scoring,
        "labels": {key: CATEGORIES[key]["label"] for key in categories},
    }


def _overall(logic_status: str, scoring: dict[str, Any]) -> str:
    if logic_status == "fail":
        return "failed"
    if logic_status == "not_verifiable":
        return "not_verifiable"
    if scoring.get("meets_threshold") is False:
        return "partially_passed"
    if logic_status == "partial":
        return "partially_passed"
    if logic_status == "pass":
        return "passed"
    return logic_status
