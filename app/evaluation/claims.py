"""Compare submitted claims with finished category results. Missing evidence is not dishonesty."""

from __future__ import annotations

from typing import Any


def verify_claims(
    claims: list[str] | None,
    categories: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for claim in claims or []:
        text = str(claim).strip()
        if not text:
            continue
        category_id = _category_for_claim(text)
        category = categories.get(category_id) if category_id else None
        if category is None:
            status = "unable_to_verify"
            reason = "No selected category maps to this claim."
        else:
            status = _status_for_category(text, category)
            reason = str(category.get("status") or "not_verifiable")
        items.append(
            {
                "claim": text,
                "category": category_id,
                "status": status,
                "reason": reason,
            }
        )
    if not items:
        overall = "unable_to_verify"
    elif all(item["status"] == "verified" for item in items):
        overall = "verified"
    elif any(item["status"] == "verified" for item in items) or any(
        item["status"] == "partially_verified" for item in items
    ):
        overall = "partially_verified"
    elif all(item["status"] == "unable_to_verify" for item in items):
        overall = "unable_to_verify"
    else:
        overall = "not_verified"
    return {"status": overall, "claims": items}


def _category_for_claim(text: str) -> str | None:
    lowered = text.lower()
    if "agent" in lowered:
        return "ai_agents"
    if "full-stack" in lowered or "fullstack" in lowered or "full stack" in lowered:
        return "fullstack"
    if "frontend" in lowered or "ui" in lowered:
        return "frontend"
    if "backend" in lowered or "api" in lowered:
        return "backend"
    if "database" in lowered or "postgres" in lowered or "sql" in lowered:
        return "database"
    if "test" in lowered:
        return "testing"
    if "ai" in lowered or "llm" in lowered or "model" in lowered:
        return "ai_integration"
    return None


def _status_for_category(text: str, category: dict[str, Any]) -> str:
    status = str(category.get("status") or "not_verifiable")
    counts = (category.get("agents") or {}) if isinstance(category.get("agents"), dict) else {}
    lowered = text.lower()
    if counts and any(word in lowered for word in ("five", "5", "four", "4", "three", "3")):
        detected = int(counts.get("detected") or 0)
        invoked = int(counts.get("actively_invoked") or 0)
        if invoked <= 0:
            return "not_verified" if detected else "unable_to_verify"
        if detected > invoked:
            return "partially_verified"
        return "verified"
    if status == "pass":
        return "verified"
    if status == "partial":
        return "partially_verified"
    if status == "fail":
        return "not_verified"
    return "unable_to_verify"
