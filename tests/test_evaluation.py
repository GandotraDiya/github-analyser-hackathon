"""Evaluation profile logic, scoring, and category selection."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.analysis.agent_evidence import count_agents
from app.evaluation.claims import verify_claims
from app.evaluation.logic import evaluate_logic
from app.evaluation.redact import redact_text
from app.evaluation.report import build_evaluation_report
from app.metrics.registry import resolve_requested
from app.schemas import AnalyzeRequest


def test_v1_request_still_runs_the_original_metrics():
    names = resolve_requested(["ai_usage"])
    assert names == [
        "repo_health",
        "fullstack",
        "frontend_backend",
        "ai_usage",
        "agent_analysis",
        "solution_fit",
    ]
    assert "database_integration" not in names


def test_profile_runs_only_mapped_metrics():
    names = resolve_requested(
        None,
        {"categories": ["database", "documentation"]},
    )
    assert names == ["database_integration", "documentation", "repo_health"]


def test_nested_logic_and_mandatory_category_cannot_be_skipped_by_or():
    statuses = {
        "ai_integration": "fail",
        "ai_agents": "pass",
        "frontend": "pass",
        "backend": "pass",
    }
    skipped = evaluate_logic(
        {
            "op": "or",
            "args": [{"category": "ai_integration"}, {"category": "ai_agents"}],
        },
        statuses,
        selected=list(statuses),
        mandatory_categories=["ai_integration"],
    )
    assert skipped["status"] == "fail"
    assert skipped["result"] is False

    nested = evaluate_logic(
        {
            "op": "and",
            "args": [
                {"category": "ai_integration"},
                {"op": "or", "args": [{"category": "ai_agents"}, {"category": "frontend"}]},
                {"op": "and", "args": [{"category": "frontend"}, {"category": "backend"}]},
            ],
        },
        {**statuses, "ai_integration": "pass"},
        selected=["ai_integration", "ai_agents", "frontend", "backend"],
    )
    assert nested["status"] == "pass"


def test_missing_evidence_scores_zero_and_fullstack_requires_a_match():
    profile = {
        "id": "stack",
        "version": 1,
        "categories": ["fullstack"],
        "logic": {"category": "fullstack"},
    }
    report = build_evaluation_report(
        {
            "fullstack": {
                "frontend": {"detected": True, "framework": "react"},
                "backend": {"detected": True, "framework": "fastapi"},
            },
            "frontend_backend": {"connected": False, "connections": []},
        },
        profile,
    )
    assert report["categories"]["fullstack"]["status"] == "fail"
    assert report["scoring"]["total_score"] == 0

    empty = build_evaluation_report(
        {},
        {"categories": ["ai_integration"], "version": 1, "id": "ai"},
    )
    assert empty["categories"]["ai_integration"]["status"] == "not_verifiable"
    assert empty["scoring"]["total_score"] == 0


def test_agent_counts_do_not_treat_symbols_as_invoked():
    counts = count_agents(
        {
            "items": [
                {"kind": "SYMBOL", "file": "a.py", "line": 1, "detail": "Planner"},
                {"kind": "SYMBOL", "file": "b.py", "line": 1, "detail": "Writer"},
                {"kind": "SYMBOL", "file": "c.py", "line": 4, "detail": "Reviewer"},
                {"kind": "SYMBOL", "file": "d.py", "line": 8, "detail": "Unused"},
                {"kind": "TOOL_CALL", "file": "a.py", "line": 20, "detail": "tool"},
                {"kind": "TOOL_CALL", "file": "b.py", "line": 20, "detail": "tool"},
            ]
        }
    )
    assert counts["detected"] == 4
    assert counts["actively_invoked"] == 2
    assert counts["not_invoked"] == 2


def test_secrets_are_redacted():
    raw = "OPENAI_API_KEY='sk-live-secret-value' and ghp_abcdefghij123456"
    redacted = redact_text(raw)
    assert "sk-live-secret-value" not in redacted
    assert "ghp_abcdefghij123456" not in redacted
    assert "<redacted>" in redacted


def test_claims_are_unable_to_verify_when_the_category_was_not_selected():
    report = verify_claims(["Uses a quantum database"], {})
    assert report["status"] == "unable_to_verify"
    assert report["claims"][0]["status"] == "unable_to_verify"


def test_bad_profile_is_rejected():
    with pytest.raises(ValidationError):
        AnalyzeRequest.model_validate(
            {
                "github_url": "https://github.com/octocat/Hello-World",
                "evaluation": {"categories": ["not_a_category"], "version": 1},
            }
        )


def test_v1_request_still_requires_context():
    with pytest.raises(ValidationError):
        AnalyzeRequest.model_validate({"github_url": "https://github.com/octocat/Hello-World"})
