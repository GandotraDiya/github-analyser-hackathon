"""Nested AND/OR over category statuses. This module does not inspect repositories."""

from __future__ import annotations

from typing import Any

Status = str
_PASSING = {"pass"}
_NEGATIVE = {"fail"}


def referenced_categories(node: dict[str, Any] | None) -> list[str]:
    if not node:
        return []
    if node.get("category"):
        return [str(node["category"])]
    found: list[str] = []
    for child in node.get("args") or []:
        if isinstance(child, dict):
            for name in referenced_categories(child):
                if name not in found:
                    found.append(name)
    return found


def evaluate_logic(
    node: dict[str, Any] | None,
    statuses: dict[str, Status],
    *,
    selected: list[str],
    mandatory_categories: list[str] | None = None,
) -> dict[str, Any]:
    """Apply the rule tree, then AND any mandatory categories so an OR cannot skip them."""
    selected_set = set(selected)
    if node is None:
        tree_status = _and([statuses.get(name, "not_verifiable") for name in selected] or ["not_verifiable"])
        expression = {"op": "and", "args": [{"category": name} for name in selected]}
    else:
        _validate_selected(node, selected_set)
        tree_status = _eval_node(node, statuses)
        expression = node

    mandatory = [name for name in (mandatory_categories or []) if name in selected_set]
    combined = tree_status
    for name in mandatory:
        combined = _and([combined, statuses.get(name, "not_verifiable")])

    return {
        "status": combined,
        "result": combined == "pass",
        "expression": expression,
        "mandatory_categories": mandatory,
    }


def _validate_selected(node: dict[str, Any], selected: set[str]) -> None:
    for name in referenced_categories(node):
        if name not in selected:
            raise ValueError(f"logic references unselected category: {name}")


def _eval_node(node: dict[str, Any], statuses: dict[str, Status]) -> Status:
    if node.get("category"):
        return statuses.get(str(node["category"]), "not_verifiable")
    op = node.get("op")
    args = [child for child in (node.get("args") or []) if isinstance(child, dict)]
    parts = [_eval_node(child, statuses) for child in args]
    if op == "or":
        return _or(parts)
    return _and(parts)


def _and(parts: list[Status]) -> Status:
    if not parts:
        return "not_verifiable"
    if any(part == "fail" for part in parts):
        return "fail"
    if any(part == "not_verifiable" for part in parts):
        return "not_verifiable"
    if any(part == "partial" for part in parts):
        return "partial"
    if all(part in _PASSING or part == "not_applicable" for part in parts):
        return "pass"
    return "fail"


def _or(parts: list[Status]) -> Status:
    if not parts:
        return "not_verifiable"
    if any(part in _PASSING for part in parts):
        return "pass"
    if any(part == "partial" for part in parts):
        return "partial"
    if parts and all(part in _NEGATIVE for part in parts):
        return "fail"
    if any(part == "not_verifiable" for part in parts):
        return "not_verifiable"
    return "fail"
