"""Signals shared by several categories. They do not add score unless a rubric weights them."""

from __future__ import annotations

from typing import Any


def collect_signals(metrics: dict[str, Any]) -> dict[str, Any]:
    ai = metrics.get("ai_usage") or {}
    agents = metrics.get("agent_analysis") or {}
    evidence = agents.get("agent_evidence") or {}
    findings = list(ai.get("ai_findings") or [])
    placeholder = [item for item in findings if item.get("status") in {"failed", "flagged"}]
    return {
        "placeholder_findings": placeholder,
        "manifest_only_dependencies": list(ai.get("manifest_only_deps") or []),
        "readme_only_agent": bool(evidence.get("naming_or_manifest_only")),
        "fake_ai_rules": [str(item.get("rule_id")) for item in placeholder if item.get("rule_id")],
    }
