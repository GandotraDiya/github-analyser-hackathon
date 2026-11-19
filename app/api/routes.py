from __future__ import annotations

import asyncio
import time
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Body, HTTPException

from app import __version__
from app.config import get_settings
from app.dispatch import dispatch_analysis_job
from app.jobs import Job, JobStatus, JobStore, new_job_id
from app.evaluation.categories import category_catalogue
from app.metrics.registry import catalogue, resolve_requested
from app.pipeline.runner import run_pipeline
from app.schemas import (
    AnalyzeRequest,
    BatchAnalyzeRequest,
    BatchAnalyzeResponse,
    ANALYZE_V1_EXAMPLE,
    ANALYZE_V2_EXAMPLE,
    HealthResponse,
    JobCreatedResponse,
    JobResponse,
    MetricCatalogueEntry,
    MetricsCatalogueResponse,
    CategoriesCatalogueResponse,
    RubricCatalogueEntry,
    RubricsCatalogueResponse,
)
from app.scoring.rubrics import rubric_catalogue

router = APIRouter()

_ANALYZE_EXAMPLES = {
    "v2_profile": {
        "summary": "V2 evaluation profile",
        "description": "Select categories and an AND/OR tree. context may be omitted. POST this body; a browser GET returns 405.",
        "value": ANALYZE_V2_EXAMPLE,
    },
    "v1_context": {
        "summary": "V1 context only",
        "description": "Runs the original metrics. context.provided_context is required.",
        "value": ANALYZE_V1_EXAMPLE,
    },
}

AnalyzeBody = Annotated[AnalyzeRequest, Body(openapi_examples=_ANALYZE_EXAMPLES)]


def _options_to_dict(req: AnalyzeRequest) -> dict[str, Any]:
    if not req.options:
        return {}
    return req.options.model_dump(exclude_none=True)


def _context_dict(req: AnalyzeRequest) -> dict[str, Any]:
    if not req.context:
        return {}
    return req.context.model_dump(exclude_none=True)


def _evaluation_dict(req: AnalyzeRequest) -> dict[str, Any] | None:
    if not req.evaluation:
        return None
    return req.evaluation.model_dump(exclude_none=True)


def _prepare(req: AnalyzeRequest) -> tuple[list[str], dict[str, Any], dict[str, Any] | None]:
    evaluation = _evaluation_dict(req)
    try:
        metrics = resolve_requested(req.metrics, evaluation)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    context = _context_dict(req)
    if evaluation is None and not (context.get("provided_context") or "").strip():
        raise HTTPException(
            status_code=400, detail="context.provided_context must be a non-empty string"
        )
    return metrics, context, evaluation


async def _enqueue(req: AnalyzeRequest, background: BackgroundTasks) -> Job:
    metrics, context, evaluation = _prepare(req)
    job = Job(
        id=new_job_id(),
        status=JobStatus.queued.value,
        github_url=req.github_url,
        github_ref=req.github_ref,
        metrics_requested=metrics,
        options=_options_to_dict(req),
        context=context,
        evaluation=evaluation,
    )
    store = JobStore()
    await asyncio.to_thread(store.create, job)
    await dispatch_analysis_job(job.id, background)
    return job


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    mode = "cloud_run_job" if settings.use_cloud_run_jobs else "inline"
    return HealthResponse(
        status="ok",
        llm_enabled=settings.llm_enabled,
        version=__version__,
        worker_mode=mode,
    )


@router.get("/metrics", response_model=MetricsCatalogueResponse)
async def list_metrics() -> MetricsCatalogueResponse:
    return MetricsCatalogueResponse(metrics=[MetricCatalogueEntry(**m) for m in catalogue()])


@router.get("/categories", response_model=CategoriesCatalogueResponse, summary="List evaluation categories")
async def list_categories() -> CategoriesCatalogueResponse:
    """Checkbox ids for a V2 profile. Each entry names the metrics that category runs."""
    return CategoriesCatalogueResponse(categories=category_catalogue())


@router.get("/rubrics", response_model=RubricsCatalogueResponse)
async def list_rubrics() -> RubricsCatalogueResponse:
    rubrics = rubric_catalogue()
    max_total = sum(float(r.get("weight") or 0) for r in rubrics)
    return RubricsCatalogueResponse(
        rubrics=[RubricCatalogueEntry(**r) for r in rubrics],
        max_total_score=max_total,
    )


@router.post("/analyze", response_model=JobCreatedResponse, summary="Queue a repository analysis")
async def analyze(body: AnalyzeBody, background: BackgroundTasks) -> JobCreatedResponse:
    """Create a Firestore job and start analysis.

    Use the **V2 evaluation profile** example to send `evaluation.categories` and `logic`.
    The **V1 context only** example keeps the original behavior.
    Poll `GET /analyze/{job_id}` for `evaluation`, `logical_evaluation`, and `claims_verification`.
    """
    job = await _enqueue(body, background)
    return JobCreatedResponse(
        job_id=job.id,
        status="queued",
        metrics_requested=list(job.metrics_requested),
    )


@router.post("/analyze/batch", response_model=BatchAnalyzeResponse, summary="Queue up to 50 analyses")
async def analyze_batch(
    body: BatchAnalyzeRequest, background: BackgroundTasks
) -> BatchAnalyzeResponse:
    if not body.items:
        raise HTTPException(status_code=400, detail="items must be a non-empty array")
    if len(body.items) > 50:
        raise HTTPException(status_code=400, detail="batch limit is 50 items")

    jobs: list[JobCreatedResponse] = []
    for item in body.items:
        job = await _enqueue(item, background)
        jobs.append(
            JobCreatedResponse(
                job_id=job.id,
                status="queued",
                metrics_requested=list(job.metrics_requested),
            )
        )
    return BatchAnalyzeResponse(jobs=jobs)


@router.get(
    "/analyze/{job_id}",
    response_model=JobResponse,
    response_model_exclude_none=True,
    summary="Poll analysis status",
)
async def get_job(job_id: str, wait_seconds: int = 0) -> JobResponse:
    """Poll job status. Pass wait_seconds (max 120) to block until done.

    A finished V2 job includes `result.evaluation`, `result.logical_evaluation`, and `result.claims_verification`.
    """
    store = JobStore()
    wait_seconds = max(0, min(wait_seconds, 120))
    deadline = time.monotonic() + wait_seconds

    while True:
        job = await asyncio.to_thread(store.get, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="job not found")
        if job.status in ("succeeded", "failed") or time.monotonic() >= deadline:
            break
        await asyncio.sleep(0.5)

    return JobResponse(
        job_id=job.id,
        status=job.status,  # type: ignore[arg-type]
        github_url=job.github_url,
        metrics_requested=list(job.metrics_requested or []),
        context=job.context,
        commit_sha=job.commit_sha,
        result=job.result,
        error=job.error,
        created_at=job.created_at.isoformat() if job.created_at else None,
        updated_at=job.updated_at.isoformat() if job.updated_at else None,
    )


@router.post(
    "/analyze/sync",
    response_model=JobResponse,
    response_model_exclude_none=True,
    summary="Analyze and wait",
)
async def analyze_sync(body: AnalyzeBody, wait_seconds: int = 120) -> JobResponse:
    """Submit analysis and wait for the result (max wait_seconds=120).

    Runs in the API process (not the Cloud Run Job worker). Subject to the
    Cloud Run *service* request timeout. Production clients should use
    POST /analyze and poll GET /analyze/{job_id}.
    """
    wait_seconds = max(5, min(wait_seconds, 120))
    metrics, context, evaluation = _prepare(body)
    job = Job(
        id=new_job_id(),
        status=JobStatus.queued.value,
        github_url=body.github_url,
        github_ref=body.github_ref,
        metrics_requested=metrics,
        options=_options_to_dict(body),
        context=context,
        evaluation=evaluation,
    )
    store = JobStore()
    await asyncio.to_thread(store.create, job)
    await run_pipeline(job.id)
    return await get_job(job.id, wait_seconds=0)
