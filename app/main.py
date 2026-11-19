from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.routes import router
from app.metrics.registry import init_registry


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Bind-first: do not call Firebase/Vertex here. Cloud Run health-checks the
    # listening port before the first request; a hung Google client would fail deploy.
    init_registry()
    yield


app = FastAPI(
    title="Repo Analysis Microservice",
    description=(
        "GitHub repository analysis for hackathon submissions. "
        "Send `evaluation` to select categories and AND/OR rules (see POST /analyze examples). "
        "Omit `evaluation` to run the original V1 metrics. "
        "Category ids are listed at GET /categories."
    ),
    version=__version__,
    lifespan=lifespan,
)
app.include_router(router)
