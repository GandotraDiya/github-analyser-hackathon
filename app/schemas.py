from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.evaluation.categories import category_ids
from app.github.validation import (
    InvalidGithubUrlError,
    UnsupportedGithubUrlError,
    normalize_github_repo_url,
)

MetricName = Literal[
    "fullstack", "frontend_backend", "ai_usage", "agent_analysis", "repo_health", "solution_fit"
]
JobStatusLiteral = Literal["queued", "running", "succeeded", "failed"]
Confidence = Literal["low", "medium", "high"]
AiIntegrationType = Literal["none", "wrapper", "rag", "agentic"]


class RubricDefinition(BaseModel):
    id: str
    label: str | None = None
    weight: float = Field(default=0, ge=0)
    max_score: float = Field(default=10, gt=0)
    metric: str | None = None


class AiEvidenceScoringConfig(BaseModel):
    """Optional overrides for the 0–100 AI integration evidence scale."""

    points: dict[str, int] | None = None
    penalties: dict[str, int] | None = None


class ScoringConfig(BaseModel):
    rubrics: list[RubricDefinition] | None = None
    ai_evidence: AiEvidenceScoringConfig | None = None


class LogicExpr(BaseModel):
    """A category leaf, or a nested `and` / `or` group. Not both."""

    op: Literal["and", "or"] | None = Field(
        default=None,
        description="Set on a group. Omit on a leaf that only has `category`.",
    )
    args: list["LogicExpr"] | None = Field(
        default=None,
        description="Child rules. Required when `op` is set.",
    )
    category: str | None = Field(
        default=None,
        description="Selected category id. Required on a leaf.",
    )

    @model_validator(mode="after")
    def _shape(self) -> "LogicExpr":
        has_category = bool(self.category)
        has_group = self.op is not None
        if has_category == has_group:
            raise ValueError("logic node must be a category leaf or an and/or group")
        if has_group and not self.args:
            raise ValueError("logic group requires args")
        if has_category and self.args:
            raise ValueError("category leaf cannot include args")
        return self


class CheckWeight(BaseModel):
    id: str
    mandatory: bool = False
    weight: float = Field(default=1, ge=0)


class CategoryScore(BaseModel):
    id: str
    weight: float = Field(default=10, ge=0)
    checks: list[CheckWeight] | None = None


class EvaluationScoring(BaseModel):
    categories: list[CategoryScore] | None = None
    min_score: float | None = Field(default=None, ge=0)


class EvaluationProfile(BaseModel):
    """Versioned hackathon rubric. The caller stores it. The result echoes id, version, and hash."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "ai-fullstack",
                "version": 1,
                "theme": "Agents for students",
                "problem_statement": "Help students plan study sessions from course materials.",
                "claims": ["Full-stack application", "Two active agents"],
                "categories": ["ai_integration", "ai_agents", "frontend", "backend"],
                "mandatory_categories": ["ai_integration"],
                "logic": {
                    "op": "and",
                    "args": [
                        {
                            "op": "or",
                            "args": [
                                {"category": "ai_integration"},
                                {"category": "ai_agents"},
                            ],
                        },
                        {
                            "op": "and",
                            "args": [
                                {"category": "frontend"},
                                {"category": "backend"},
                            ],
                        },
                    ],
                },
            }
        }
    )

    id: str = Field(default="custom", description="Profile name stored by the hackathon app.")
    version: int = Field(default=1, ge=1, description="Profile version. Echoed on the job result.")
    theme: str | None = Field(default=None, description="Hackathon theme. Used by problem_alignment.")
    problem_statement: str | None = Field(
        default=None,
        description="Problem the repository should address. Used by problem_alignment.",
    )
    expected_features: list[str] | None = Field(
        default=None,
        description="Features the implementation should contain.",
    )
    claims: list[str] | None = Field(
        default=None,
        description="Participant claims compared with category results. Unmapped claims are unable_to_verify.",
    )
    categories: list[str] = Field(
        min_length=1,
        description="Ids from GET /categories. Only these categories are scored.",
        json_schema_extra={"examples": [["ai_integration", "frontend", "backend"]]},
    )
    mandatory_categories: list[str] = Field(
        default_factory=list,
        description="Selected categories that an OR group cannot bypass.",
    )
    logic: LogicExpr | None = Field(
        default=None,
        description="Nested and/or tree. Omit to require every selected category (AND).",
    )
    scoring: EvaluationScoring | None = Field(
        default=None,
        description="Optional category and check weights. Omitted checks use equal weight.",
    )

    @model_validator(mode="after")
    def _known_categories(self) -> "EvaluationProfile":
        known = set(category_ids())
        unknown = [name for name in self.categories if name not in known]
        if unknown:
            raise ValueError(f"unknown categories: {', '.join(unknown)}")
        extra = [name for name in self.mandatory_categories if name not in self.categories]
        if extra:
            raise ValueError("mandatory_categories must also be selected")
        if self.logic is not None:
            missing = [
                name
                for name in _logic_categories(self.logic)
                if name not in self.categories
            ]
            if missing:
                raise ValueError(
                    "logic references unselected categories: " + ", ".join(missing)
                )
        return self


def _logic_categories(node: LogicExpr) -> list[str]:
    if node.category:
        return [node.category]
    found: list[str] = []
    for child in node.args or []:
        for name in _logic_categories(child):
            if name not in found:
                found.append(name)
    return found


LogicExpr.model_rebuild()


class SubmissionContext(BaseModel):
    """Free-form project context paragraph used to ground repository evaluation."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "provided_context": (
                    "This project is a multi-agent LangGraph study planner that uses RAG over "
                    "course materials and Gemini to help students build personalized study schedules."
                ),
                "rubrics": ["Uses an LLM", "Has real agent orchestration", "Full-stack demo"],
            }
        }
    )

    provided_context: str = Field(
        ...,
        min_length=1,
        description="Plain-text paragraph describing the project — what it is and what it should do.",
    )
    track: str | None = None
    rubrics: list[str] | None = Field(
        default=None,
        description="Optional judging rubrics / must-haves the LLM should check against.",
    )
    scoring: ScoringConfig | None = Field(
        default=None,
        description="Optional per-request rubric weight overrides.",
    )
    extra: dict[str, Any] = Field(
        default_factory=dict,
        description="Free-form organizer fields (theme, constraints, etc.).",
    )


class AnalyzeOptions(BaseModel):
    agent_analysis: dict[str, Any] = Field(default_factory=dict)
    ai_usage: dict[str, Any] = Field(default_factory=dict)
    fullstack: dict[str, Any] = Field(default_factory=dict)
    frontend_backend: dict[str, Any] = Field(default_factory=dict)
    repo_health: dict[str, Any] = Field(default_factory=dict)
    solution_fit: dict[str, Any] = Field(default_factory=dict)
    scoring: ScoringConfig | None = None


ANALYZE_V2_EXAMPLE: dict[str, Any] = {
    "github_url": "https://github.com/fossasia/visdom",
    "github_ref": "master",
    "evaluation": {
        "id": "ai-fullstack",
        "version": 1,
        "theme": "Live visualization for machine learning",
        "problem_statement": "Plot training metrics in a web dashboard.",
        "claims": ["Full-stack application"],
        "categories": ["ai_integration", "frontend", "backend", "fullstack", "documentation"],
        "logic": {
            "op": "and",
            "args": [
                {"category": "frontend"},
                {"category": "backend"},
            ],
        },
    },
}

ANALYZE_V1_EXAMPLE: dict[str, Any] = {
    "github_url": "https://github.com/owner/repo",
    "context": {
        "provided_context": (
            "This project is a multi-agent LangGraph study planner that uses RAG over "
            "course materials and Gemini to help students build personalized study schedules."
        ),
        "rubrics": ["Uses an LLM", "Has real agent orchestration", "Full-stack demo"],
    },
}


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": ANALYZE_V2_EXAMPLE})

    github_url: str = Field(description="https://github.com/owner/repo. Pull request URLs are rejected.")
    github_ref: str | None = Field(
        default=None,
        description="Optional branch name or 40-character commit SHA. Defaults to the repository default branch.",
    )
    evaluation: EvaluationProfile | None = Field(
        default=None,
        description="V2 profile. When set, only its categories run and context may be omitted.",
    )
    context: SubmissionContext | None = Field(
        default=None,
        description="Required when evaluation is omitted. Optional for a V2 profile.",
    )
    metrics: list[str] | None = Field(
        default=None,
        description="Ignored. V1 runs the original metrics. A V2 profile selects metrics from its categories.",
    )
    options: AnalyzeOptions | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_context_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        ctx = data.get("context")
        if isinstance(ctx, dict):
            legacy = [
                k
                for k in ("problem_statement", "solution_description", "team_name", "text")
                if k in ctx
            ]
            if legacy:
                raise ValueError(
                    "Use context.provided_context (single combined string). "
                    f"Unsupported fields: {legacy}"
                )
        return data

    @model_validator(mode="after")
    def _context_or_profile(self) -> "AnalyzeRequest":
        if self.evaluation is None:
            text = ""
            if self.context is not None:
                text = (self.context.provided_context or "").strip()
            if not text:
                raise ValueError("context.provided_context must be a non-empty string")
        if self.github_ref:
            ref = self.github_ref.strip()
            if (
                len(ref) > 128
                or ref.startswith("/")
                or ".." in ref
                or not re.fullmatch(r"[A-Za-z0-9._/\-]+", ref)
            ):
                raise ValueError("github_ref must be a branch name or commit SHA")
            self.github_ref = ref
        return self

    @field_validator("github_url")
    @classmethod
    def validate_github_url(cls, v: str) -> str:
        try:
            return normalize_github_repo_url(v)
        except InvalidGithubUrlError as exc:
            raise ValueError(str(exc)) from exc
        except UnsupportedGithubUrlError as exc:
            raise ValueError(str(exc)) from exc


class BatchAnalyzeRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"items": [ANALYZE_V2_EXAMPLE]}}
    )

    items: list[AnalyzeRequest]


class JobCreatedResponse(BaseModel):
    job_id: str
    status: JobStatusLiteral
    metrics_requested: list[str]


class BatchAnalyzeResponse(BaseModel):
    jobs: list[JobCreatedResponse]


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "example": {
                "id": "ev_123",
                "rule_id": "AI.DYNAMIC_INPUT",
                "file": "backend/chat.py",
                "line": 32,
                "symbol": "chat",
                "description": "Request message reaches Gemini model invocation",
            }
        },
    )

    id: str | None = None
    rule_id: str | None = None
    file: str | None = None
    line: int | None = None
    symbol: str | None = None
    description: str | None = None


class AiResultSummary(BaseModel):
    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "example": {
                "detected": True,
                "providers": ["gemini"],
                "integration_level": 6,
                "classification": "genuine_ai_integration",
                "model_invocation_detected": True,
                "user_input_reaches_model": True,
                "model_output_used": True,
                "hardcoded_response_detected": False,
                "confidence": 0.95,
            }
        },
    )

    detected: bool = False
    providers: list[str] = Field(default_factory=list)
    integration_level: int = 0
    classification: str = "no_ai"
    model_invocation_detected: bool = False
    user_input_reaches_model: bool = False
    model_output_used: bool = False
    hardcoded_response_detected: bool = False
    confidence: float = 0.0


class AnalysisResult(BaseModel):
    """Explainable job result. Legacy keys (`repo`, `verdict`, `analysis`, `context`) are allowed."""

    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "example": {
                "access": {"is_public": True},
                "repository": {"owner": "owner", "name": "repo"},
                "architecture": {"application_type": "full_stack"},
                "frontend_backend": {"connected": True},
                "ai": {
                    "detected": True,
                    "providers": ["gemini"],
                    "integration_level": 6,
                    "classification": "genuine_ai_integration",
                    "model_invocation_detected": True,
                    "user_input_reaches_model": True,
                    "model_output_used": True,
                    "hardcoded_response_detected": False,
                    "confidence": 0.95,
                },
                "agents": {"classification": "NO_AGENT"},
                "solution_fit": {"implementation_matches_claim": True},
                "metrics": {},
                "scoring": {"total_score": 0, "profile_id": "ai-fullstack", "profile_version": 1},
                "evaluation": {
                    "overall_status": "partially_passed",
                    "profile": {"id": "ai-fullstack", "version": 1, "hash": "abc123"},
                    "categories": {
                        "fullstack": {"status": "fail"},
                        "ai_agents": {
                            "status": "partial",
                            "agents": {
                                "detected": 4,
                                "implemented": 3,
                                "actively_invoked": 2,
                                "not_invoked": 2,
                            },
                        },
                    },
                },
                "logical_evaluation": {
                    "status": "fail",
                    "result": False,
                    "expression": {"op": "and", "args": [{"category": "frontend"}, {"category": "backend"}]},
                },
                "claims_verification": {"status": "partially_verified", "claims": []},
                "evidence": [
                    {
                        "id": "ev_123",
                        "rule_id": "AI.DYNAMIC_INPUT",
                        "file": "backend/chat.py",
                        "line": 32,
                        "symbol": "chat",
                        "description": "Request message reaches Gemini model invocation",
                    }
                ],
                "limitations": [
                    "Dynamic import could not be resolved",
                    "Frontend URL constructed at runtime",
                ],
                "metadata": {"version": "0.1.0", "uncertain_results_are_not_proven": True},
            }
        },
    )

    access: dict[str, Any] = Field(default_factory=dict)
    repository: dict[str, Any] = Field(default_factory=dict)
    architecture: dict[str, Any] = Field(default_factory=dict)
    frontend_backend: dict[str, Any] = Field(default_factory=dict)
    ai: AiResultSummary = Field(default_factory=AiResultSummary)
    agents: dict[str, Any] = Field(default_factory=dict)
    solution_fit: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    scoring: dict[str, Any] = Field(default_factory=dict)
    evaluation: dict[str, Any] | None = Field(
        default=None,
        description="Present for a V2 profile: per-category checks, agent counts, and profile hash.",
    )
    logical_evaluation: dict[str, Any] | None = Field(
        default=None,
        description="Result of the AND/OR tree. result is true only when status is pass.",
    )
    claims_verification: dict[str, Any] | None = Field(
        default=None,
        description="verified, partially_verified, not_verified, or unable_to_verify.",
    )
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    repo: dict[str, Any] | None = None
    context: dict[str, Any] | None = None
    verdict: dict[str, Any] | None = None
    analysis: dict[str, Any] | None = None


class JobResponse(BaseModel):
    job_id: str
    status: JobStatusLiteral
    github_url: str
    metrics_requested: list[str]
    context: dict[str, Any] | None = None
    commit_sha: str | None = None
    result: AnalysisResult | None = None
    error: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class MetricCatalogueEntry(BaseModel):
    name: str
    tier: Literal["static", "llm"]
    description: str
    depends_on: list[str] = Field(default_factory=list)
    always_on: bool = False
    skippable_when: str | None = None
    requires_context: bool = False
    output_schema: dict[str, Any]
    default_options: dict[str, Any] = Field(default_factory=dict)


class MetricsCatalogueResponse(BaseModel):
    metrics: list[MetricCatalogueEntry]


class CategoryCatalogueEntry(BaseModel):
    id: str
    label: str
    description: str
    metrics: list[str]
    default_checks: list[str]


class CategoriesCatalogueResponse(BaseModel):
    categories: list[CategoryCatalogueEntry]


class RubricCatalogueEntry(BaseModel):
    id: str
    label: str
    weight: float
    weight_percent: float | None = None
    max_score: float
    metric: str | None = None


class RubricsCatalogueResponse(BaseModel):
    rubrics: list[RubricCatalogueEntry]
    max_total_score: float


class HealthResponse(BaseModel):
    status: str
    llm_enabled: bool
    version: str
    worker_mode: Literal["cloud_run_job", "inline"] = "inline"
