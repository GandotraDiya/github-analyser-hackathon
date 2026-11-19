"""Lint config and source-file counts. Does not run a linter."""

from __future__ import annotations

from app.metrics.base import Metric, MetricContext, MetricResult

_LINTERS = {
    "ruff.toml",
    ".ruff.toml",
    "pyproject.toml",
    ".eslintrc",
    ".eslintrc.js",
    ".eslintrc.cjs",
    ".eslintrc.json",
    "eslint.config.js",
    ".prettierrc",
    "biome.json",
    "mypy.ini",
}
_SOURCE = (".py", ".ts", ".tsx", ".js", ".jsx")


def _paths(ctx: MetricContext) -> list[str]:
    return [item["path"] for item in ctx.snapshot.tree if item.get("type") == "blob"]


class CodeQualityMetric(Metric):
    name = "code_quality"
    tier = "static"
    description = "Formatter and linter config plus a source-file count."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        paths = _paths(ctx)
        linters = [path for path in paths if path.rsplit("/", 1)[-1] in _LINTERS]
        source_files = [
            path
            for path in paths
            if path.endswith(_SOURCE) and "node_modules" not in path and ".venv" not in path
        ]
        return MetricResult(
            name=self.name,
            status="ok",
            data={"linter_files": linters[:12], "source_files": len(source_files)},
        )
