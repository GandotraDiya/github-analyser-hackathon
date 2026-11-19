"""README coverage using the existing readme scorer."""

from __future__ import annotations

from app.metrics.base import Metric, MetricContext, MetricResult
from app.scoring.readme_quality import analyze_readme, find_readme_content


class DocumentationMetric(Metric):
    name = "documentation"
    tier = "static"
    description = "README quality and setup instructions."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        path, content = find_readme_content(ctx.snapshot.tree, ctx.snapshot.file_contents)
        data = analyze_readme(content)
        data["readme_path"] = path
        return MetricResult(name=self.name, status="ok", data=data)
