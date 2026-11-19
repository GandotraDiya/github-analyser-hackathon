from __future__ import annotations

from app.metrics.agent_analysis import AgentAnalysisMetric
from app.metrics.ai_usage import AiUsageMetric
from app.metrics.base import Metric
from app.metrics.code_quality import CodeQualityMetric
from app.metrics.database_integration import DatabaseIntegrationMetric
from app.metrics.devops import DevopsMetric
from app.metrics.documentation import DocumentationMetric
from app.metrics.frontend_backend import FrontendBackendMetric
from app.metrics.fullstack import FullstackMetric
from app.metrics.performance_signals import PerformanceSignalsMetric
from app.metrics.repo_health import RepoHealthMetric
from app.metrics.security_review import SecurityReviewMetric
from app.metrics.solution_fit import SolutionFitMetric
from app.metrics.testing_reliability import TestingReliabilityMetric

_REGISTRY: dict[str, Metric] = {}


def _register(metric: Metric) -> None:
    _REGISTRY[metric.name] = metric


def init_registry() -> None:
    if _REGISTRY:
        return
    for metric in (
        RepoHealthMetric(),
        FullstackMetric(),
        FrontendBackendMetric(),
        AiUsageMetric(),
        AgentAnalysisMetric(),
        SolutionFitMetric(),
        DatabaseIntegrationMetric(),
        DevopsMetric(),
        SecurityReviewMetric(),
        TestingReliabilityMetric(),
        CodeQualityMetric(),
        PerformanceSignalsMetric(),
        DocumentationMetric(),
    ):
        _register(metric)


def get_metric(name: str) -> Metric | None:
    init_registry()
    return _REGISTRY.get(name)


def all_metrics() -> list[Metric]:
    init_registry()
    return list(_REGISTRY.values())


def default_metric_names() -> list[str]:
    """Selectable metrics (excludes always-on which is forced separately)."""
    init_registry()
    return [m.name for m in _REGISTRY.values() if not m.always_on]


# V1 clients omit an evaluation profile and still receive this set, not later categories.
_V1_METRICS = (
    "repo_health",
    "fullstack",
    "frontend_backend",
    "ai_usage",
    "agent_analysis",
    "solution_fit",
)


def resolve_requested(metrics: list[str] | None, evaluation: dict | None = None) -> list[str]:
    """V1 ignores the request list. A profile runs only the metrics its categories need."""
    del metrics
    init_registry()
    if evaluation:
        from app.evaluation.categories import metrics_for_categories

        chosen = metrics_for_categories(list(evaluation.get("categories") or []))
    else:
        chosen = [name for name in _V1_METRICS if name in _REGISTRY]
    if "repo_health" not in chosen:
        chosen.append("repo_health")
    return chosen


def catalogue() -> list[dict]:
    init_registry()
    return [
        {
            "name": m.name,
            "tier": m.tier,
            "description": m.description,
            "depends_on": m.depends_on,
            "always_on": m.always_on,
            "requires_context": getattr(m, "requires_context", False),
            "skippable_when": m.skippable_when,
            "output_schema": m.output_schema,
            "default_options": m.default_options,
        }
        for m in _REGISTRY.values()
    ]
