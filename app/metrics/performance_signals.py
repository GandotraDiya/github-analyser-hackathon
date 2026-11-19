"""Filename hints for caching and async work. Does not measure runtime cost."""

from __future__ import annotations

from app.metrics.base import Metric, MetricContext, MetricResult


def _paths(ctx: MetricContext) -> list[str]:
    return [item["path"] for item in ctx.snapshot.tree if item.get("type") == "blob"]


class PerformanceSignalsMetric(Metric):
    name = "performance_signals"
    tier = "static"
    description = "Cache and worker filenames. Not a benchmark."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        paths = _paths(ctx)
        cache_files = [path for path in paths if "cache" in path.lower()][:8]
        async_files = [path for path in paths if any(token in path.lower() for token in ("worker", "queue", "celery", "bull"))][:8]
        return MetricResult(
            name=self.name,
            status="ok",
            data={"cache_files": cache_files, "async_files": async_files},
        )
