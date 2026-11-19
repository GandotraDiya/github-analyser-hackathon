"""Redacted secret and committed-env findings. Values are never returned."""

from __future__ import annotations

from app.evaluation.redact import contains_secret, redact_text
from app.metrics.base import Metric, MetricContext, MetricResult

_ENV_NAMES = {".env", ".env.local", ".env.production"}
_AUTH_HINTS = ("auth", "middleware", "jwt", "session")


def _paths(ctx: MetricContext) -> list[str]:
    return [item["path"] for item in ctx.snapshot.tree if item.get("type") == "blob"]


class SecurityReviewMetric(Metric):
    name = "security_review"
    tier = "static"
    description = "Committed env files and redacted credential patterns in fetched text."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        paths = _paths(ctx)
        env_files = [
            path
            for path in paths
            if path.rsplit("/", 1)[-1] in _ENV_NAMES and "example" not in path.lower()
        ]
        auth_files = [path for path in paths if any(hint in path.lower() for hint in _AUTH_HINTS)][:12]
        findings: list[dict[str, str]] = []
        for commit in ctx.snapshot.commits[:50]:
            message = ((commit.get("commit") or {}).get("message") or "")
            if contains_secret(message):
                findings.append({"source": "commit_message", "redacted": redact_text(message)[:240]})
        for path, content in ctx.snapshot.file_contents.items():
            if contains_secret(content):
                findings.append({"source": path, "redacted": redact_text(content[:500])[:240]})
        return MetricResult(
            name=self.name,
            status="ok",
            data={
                "committed_env_files": env_files,
                "auth_files": auth_files,
                "redacted_findings": findings[:8],
            },
        )
