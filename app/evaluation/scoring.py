"""Score finished checks. Weights live on the profile, not inside metric modules."""

from __future__ import annotations

from typing import Any

from app.evaluation.categories import CATEGORIES


def score_profile(
    category_results: dict[str, dict[str, Any]],
    profile: dict[str, Any],
) -> dict[str, Any]:
    selected = list(profile.get("categories") or [])
    configured = {
        str(row.get("id")): row
        for row in ((profile.get("scoring") or {}).get("categories") or [])
        if isinstance(row, dict) and row.get("id")
    }
    rows: list[dict[str, Any]] = []
    total = 0.0
    max_total = 0.0
    for category_id in selected:
        spec = CATEGORIES[category_id]
        result = category_results.get(category_id) or {"status": "not_verifiable", "checks": {}}
        weight_row = configured.get(category_id) or {}
        weight = float(weight_row.get("weight", 10))
        check_specs = weight_row.get("checks") or [
            {"id": check_id, "mandatory": check_id in spec["default_mandatory"], "weight": 1}
            for check_id in spec["default_checks"]
        ]
        earned, possible, blocked = _score_checks(result.get("checks") or {}, check_specs)
        max_total += weight
        ratio = (earned / possible) if possible else 0.0
        if blocked:
            ratio = 0.0
        weighted = round(ratio * weight, 2)
        total += weighted
        status = result.get("status") or "not_verifiable"
        rows.append(
            {
                "id": category_id,
                "label": spec["label"],
                "score": weighted,
                "max_score": weight,
                "weight": weight,
                "weight_percent": 0.0,
                "weighted_score": weighted,
                "metric": ",".join(spec["metrics"]),
                "reason": status,
                "status": status,
            }
        )
    if max_total:
        for row in rows:
            row["weight_percent"] = round(float(row["weight"]) / max_total * 100, 1)
    min_score = (profile.get("scoring") or {}).get("min_score")
    return {
        "total_score": round(total, 2),
        "max_total_score": round(max_total, 2),
        "rubrics": rows,
        "min_score": min_score,
        "meets_threshold": True if min_score is None else total >= float(min_score),
    }


def _score_checks(
    checks: dict[str, Any],
    specs: list[dict[str, Any]],
) -> tuple[float, float, bool]:
    earned = 0.0
    possible = 0.0
    blocked = False
    for spec in specs:
        check_id = str(spec.get("id") or "")
        if not check_id:
            continue
        weight = float(spec.get("weight") or 0)
        possible += weight
        status = str((checks.get(check_id) or {}).get("status") or "not_verifiable")
        mandatory = bool(spec.get("mandatory"))
        if mandatory and status in {"fail", "not_verifiable"}:
            blocked = True
        elif status == "pass":
            earned += weight
        elif status == "partial":
            earned += weight * 0.5
        elif status == "not_applicable":
            possible -= weight
    return earned, possible, blocked
