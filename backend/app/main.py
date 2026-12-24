
from contextlib import asynccontextmanager

import os
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from backend.app.api.audit import router as audit_router
from backend.app.api.auth import router as auth_router
from backend.app.api.evaluation import router as evaluation_router
from backend.app.api.jobs import router as jobs_router
from backend.app.api.models import router as models_router
from backend.app.api.rankings import router as rankings_router
from backend.app.api.resumes import router as resumes_router
from backend.app.api.stats import router as stats_router
from backend.app.database.database import SessionLocal
from backend.app.database.init_db import init_db
from backend.app.services.model_registry import seed_registry


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as session:
        seed_registry(session)
    yield


app = FastAPI(
    title="Advanced Agentic ATS",
    description="Evidence-based Agentic Applicant Tracking System",
    version="1.1.0",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Per-client request cap (default 600/min; set ATS_RATE_LIMIT_PER_MIN to change)."""
    limit = int(os.environ.get("ATS_RATE_LIMIT_PER_MIN", "600"))
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    window = _hits[client]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit:
        return JSONResponse({"detail": "Rate limit exceeded. Slow down."}, status_code=429,
                            headers={"Retry-After": "60"})
    window.append(now)
    return await call_next(request)


app.include_router(resumes_router)
app.include_router(jobs_router)
app.include_router(models_router)
app.include_router(auth_router)
app.include_router(rankings_router)
app.include_router(audit_router)
app.include_router(evaluation_router)
app.include_router(stats_router)


WEB_DIR = Path(__file__).resolve().parents[2] / "frontend" / "web"
if WEB_DIR.exists():
    app.mount("/app", StaticFiles(directory=WEB_DIR, html=True), name="web")


@app.get("/ui", include_in_schema=False)
def ui():
    return RedirectResponse("/app/")


@app.get("/")
def root():
    return {
        "project": "Advanced Agentic ATS",
        "status": "running",
        "version": "1.1.0",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "database": "initialized",
    }
