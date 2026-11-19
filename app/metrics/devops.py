"""Deployment configuration presence. Does not prove a live deployment."""

from __future__ import annotations

from app.metrics.base import Metric, MetricContext, MetricResult


def _paths(ctx: MetricContext) -> list[str]:
    return [item["path"] for item in ctx.snapshot.tree if item.get("type") == "blob"]


class DevopsMetric(Metric):
    name = "devops"
    tier = "static"
    description = "Docker, compose, and CI config files."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        paths = _paths(ctx)
        container = [
            path
            for path in paths
            if path.rsplit("/", 1)[-1].lower() in {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
            or path.endswith("cloudbuild.yaml")
        ]
        ci = [path for path in paths if ".github/workflows/" in path or path.endswith(("render.yaml", "vercel.json", "fly.toml"))]
        return MetricResult(
            name=self.name,
            status="ok",
            data={"container_files": container[:12], "ci_files": ci[:12]},
        )
