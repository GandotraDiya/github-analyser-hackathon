"""Test file presence. Does not execute tests."""

from __future__ import annotations

from app.metrics.base import Metric, MetricContext, MetricResult

_ASSERT = ("assert ", "expect(", "pytest", "unittest")


def _paths(ctx: MetricContext) -> list[str]:
    return [item["path"] for item in ctx.snapshot.tree if item.get("type") == "blob"]


class TestingReliabilityMetric(Metric):
    name = "testing_reliability"
    tier = "static"
    description = "Test files and whether fetched tests contain assertions."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        paths = _paths(ctx)
        tests = [
            path
            for path in paths
            if "/test" in f"/{path.lower()}"
            or path.rsplit("/", 1)[-1].startswith("test_")
            or path.endswith(".spec.ts")
            or path.endswith(".test.ts")
            or path.endswith(".test.js")
        ]
        assertion_files = 0
        for path in tests:
            content = ctx.snapshot.file_contents.get(path) or ""
            if any(token in content for token in _ASSERT):
                assertion_files += 1
        ci_text = "\n".join(
            content
            for path, content in ctx.snapshot.file_contents.items()
            if ".github/workflows/" in path or path.endswith(("cloudbuild.yaml", "render.yaml"))
        ).lower()
        return MetricResult(
            name=self.name,
            status="ok",
            data={
                "test_files": tests[:20],
                "assertion_files": assertion_files,
                "ci_mentions_tests": "pytest" in ci_text or "npm test" in ci_text or "go test" in ci_text,
            },
        )
