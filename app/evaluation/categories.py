"""Selectable evaluation categories. The logic engine does not know how they are measured."""

from __future__ import annotations

from typing import Any

# Metric names are existing pipeline ids, plus thin static metrics registered beside them.
# Adapters with an empty metric list only read results the pipeline already produced.
CATEGORIES: dict[str, dict[str, Any]] = {
    "ai_integration": {
        "label": "AI Integration",
        "description": "SDK, configuration, invocation, and whether model output is used.",
        "metrics": ["ai_usage"],
        "default_checks": ["sdk", "configuration", "invocation", "output_used", "meaningful_usage", "error_handling"],
        "default_mandatory": ["invocation", "meaningful_usage"],
    },
    "ai_agents": {
        "label": "AI Agents / Agentic Systems",
        "description": "Detected, implemented, invoked, and orchestrated agents with file evidence.",
        "metrics": ["ai_usage", "agent_analysis"],
        "default_checks": ["framework", "detected", "implemented", "invoked", "orchestrated"],
        "default_mandatory": ["invoked"],
    },
    "frontend": {
        "label": "Frontend Development",
        "description": "Frontend framework and UI evidence. Folder names are not enough.",
        "metrics": ["fullstack", "frontend_backend"],
        "default_checks": ["framework", "api_calls", "responsive"],
        "default_mandatory": ["framework"],
    },
    "backend": {
        "label": "Backend Development",
        "description": "Backend framework and route evidence.",
        "metrics": ["fullstack", "frontend_backend"],
        "default_checks": ["framework", "endpoints", "validation"],
        "default_mandatory": ["framework"],
    },
    "fullstack": {
        "label": "Full-stack Implementation",
        "description": "Both sides exist and at least one frontend call matches a backend route.",
        "metrics": ["fullstack", "frontend_backend"],
        "default_checks": ["frontend_present", "backend_present", "connected"],
        "default_mandatory": ["connected"],
    },
    "architecture": {
        "label": "System Architecture",
        "description": "Application type and separation signals already produced by fullstack classification.",
        "metrics": ["fullstack"],
        "default_checks": ["application_type", "modularity"],
        "default_mandatory": [],
    },
    "database": {
        "label": "Database Integration",
        "description": "Database client or query usage, not an unused dependency.",
        "metrics": ["database_integration"],
        "default_checks": ["technology", "usage"],
        "default_mandatory": ["usage"],
    },
    "api_integration": {
        "label": "API Integration",
        "description": "Internal route matches and external client calls.",
        "metrics": ["frontend_backend"],
        "default_checks": ["internal_routes", "external_clients"],
        "default_mandatory": [],
    },
    "devops": {
        "label": "Deployment and DevOps",
        "description": "Deployment files present. This does not prove the app is deployed.",
        "metrics": ["devops"],
        "default_checks": ["container", "ci", "deployed"],
        "default_mandatory": [],
    },
    "security": {
        "label": "Security",
        "description": "Committed env files and redacted credential patterns. Not a CVE scan.",
        "metrics": ["security_review"],
        "default_checks": ["committed_env", "hardcoded_secrets", "auth_reference"],
        "default_mandatory": ["committed_env"],
    },
    "testing": {
        "label": "Testing and Reliability",
        "description": "Test files and CI config. A file existing is not a passing run.",
        "metrics": ["testing_reliability"],
        "default_checks": ["test_files", "assertions", "ci_runs_tests"],
        "default_mandatory": [],
    },
    "code_quality": {
        "label": "Code Quality and Maintainability",
        "description": "Lint and formatting config plus rough module layout.",
        "metrics": ["code_quality"],
        "default_checks": ["linters", "layout"],
        "default_mandatory": [],
    },
    "problem_alignment": {
        "label": "Problem Statement and Theme Alignment",
        "description": "Compares the hackathon brief with implementation evidence, not README keywords alone.",
        "metrics": ["solution_fit"],
        "default_checks": ["alignment", "claimed_features"],
        "default_mandatory": ["alignment"],
    },
    "functional_completeness": {
        "label": "Functional Completeness",
        "description": "Connected workflows versus placeholders. Runtime behavior is not executed.",
        "metrics": ["fullstack", "frontend_backend", "ai_usage"],
        "default_checks": ["connected_workflow", "placeholders"],
        "default_mandatory": [],
    },
    "authenticity": {
        "label": "Repository Authenticity and Implementation Depth",
        "description": "Manifest-only and placeholder signals. Does not judge how the code was written.",
        "metrics": ["ai_usage", "agent_analysis"],
        "default_checks": ["manifest_only", "placeholders"],
        "default_mandatory": [],
    },
    "performance": {
        "label": "Performance and Scalability",
        "description": "Static hints such as caches or async jobs. Query cost is not measured.",
        "metrics": ["performance_signals"],
        "default_checks": ["caching", "async_work"],
        "default_mandatory": [],
    },
    "documentation": {
        "label": "Documentation",
        "description": "README setup and usage coverage.",
        "metrics": ["documentation"],
        "default_checks": ["readme", "setup"],
        "default_mandatory": ["readme"],
    },
    "github_practices": {
        "label": "GitHub Development Practices",
        "description": "History shape. Commit counts are not a quality score.",
        "metrics": ["repo_health"],
        "default_checks": ["history", "messages"],
        "default_mandatory": [],
    },
    "innovation": {
        "label": "Innovation and Differentiation",
        "description": "Qualitative note tied to implemented capabilities. Not an originality score.",
        "metrics": ["ai_usage", "fullstack"],
        "default_checks": ["implemented_capabilities"],
        "default_mandatory": [],
    },
}


def category_ids() -> list[str]:
    return list(CATEGORIES)


def metrics_for_categories(selected: list[str]) -> list[str]:
    """Metric ids to run for a profile. repo_health stays available for GitHub practices."""
    names: list[str] = []
    for category_id in selected:
        spec = CATEGORIES.get(category_id)
        if spec is None:
            raise ValueError(f"unknown category: {category_id}")
        for name in spec["metrics"]:
            if name not in names:
                names.append(name)
    if "repo_health" not in names:
        names.append("repo_health")
    return names


def category_catalogue() -> list[dict[str, Any]]:
    return [
        {
            "id": category_id,
            "label": spec["label"],
            "description": spec["description"],
            "metrics": list(spec["metrics"]),
            "default_checks": list(spec["default_checks"]),
        }
        for category_id, spec in CATEGORIES.items()
    ]
