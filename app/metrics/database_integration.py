"""Database client and query filenames. A declared package alone is not usage."""

from __future__ import annotations

from app.metrics.base import Metric, MetricContext, MetricResult

_TECH = {
    "prisma": "prisma",
    "sqlalchemy": "sqlalchemy",
    "mongoose": "mongoose",
    "firebase": "firestore",
    "firestore": "firestore",
    "psycopg": "postgres",
    "asyncpg": "postgres",
    "pymongo": "mongodb",
    "sequelize": "sequelize",
    "typeorm": "typeorm",
    "drizzle": "drizzle",
}
_USE_HINTS = ("query", "session", "collection", "migrate", "schema.prisma", "models.py")


def _paths(ctx: MetricContext) -> list[str]:
    return [item["path"] for item in ctx.snapshot.tree if item.get("type") == "blob"]


class DatabaseIntegrationMetric(Metric):
    name = "database_integration"
    tier = "static"
    description = "Database technology and whether a client or schema file is present."
    output_schema = {"type": "object"}

    async def run(self, ctx: MetricContext) -> MetricResult:
        paths = _paths(ctx)
        manifests = "\n".join(ctx.snapshot.package_manifests.values()).lower()
        technologies: list[str] = []
        for token, label in _TECH.items():
            if token in manifests or any(token in path.lower() for path in paths):
                if label not in technologies:
                    technologies.append(label)
        use_files = [
            path
            for path in paths
            if any(hint in path.lower() for hint in _USE_HINTS)
        ]
        used = bool(use_files) or any(label in {"prisma", "drizzle"} and any(path.endswith("schema.prisma") for path in paths) for label in technologies)
        evidence = use_files[0] if use_files else ("Manifest mentions a database client." if technologies else "No database client or schema.")
        return MetricResult(
            name=self.name,
            status="ok",
            data={
                "technologies": technologies,
                "used": used and bool(technologies or use_files),
                "use_files": use_files[:12],
                "evidence": evidence,
            },
        )
