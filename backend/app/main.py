"""
FinWise AI — FastAPI Application Entry Point
AI-Powered Financial Decision Intelligence & Digital Twin Platform
Team Synapse | KIET University
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.database.database import init_db
from app.core.config import settings
from app.core.ratelimit import RateLimitMiddleware
from app.routers import (
    auth, baseline, decisions, insights, twin, transactions,
    copilot, goals, alerts, reports, security_center, automation,
)
from app.services.automation import scheduler


logger = logging.getLogger("finwise")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Lightweight in-process scheduler: evaluates automation ONLY while the
    # backend is running. Nothing executes when the application is stopped.
    if settings.automation_enabled:
        scheduler.start()
    try:
        yield
    finally:
        scheduler.stop()


app = FastAPI(
    title="FinWise AI API",
    description=(
        "AI-Powered Financial Decision Intelligence & Digital Twin Platform — "
        "predict the financial consequences of decisions before making them. "
        "KIET University, Team Synapse."
    ),
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS — allow the React dev server and production build origins from settings
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory per-IP rate limiting for auth and general API routes
app.add_middleware(RateLimitMiddleware)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Fail safe: log the real error server-side, return a generic payload."""
    logger.exception(f"Unhandled error on {request.url.path}: {exc}")
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/", tags=["health"])
def health():
    return {"status": "ok", "app": "FinWise AI", "version": "2.0.0"}


@app.get("/health", tags=["health"])
def health_check():
    return {"status": "ok", "version": "2.0.0"}


# Register routers
app.include_router(auth.router)
app.include_router(baseline.router)
app.include_router(decisions.router)
app.include_router(insights.router)
app.include_router(twin.router)
app.include_router(transactions.router)
app.include_router(copilot.router)
app.include_router(goals.router)
app.include_router(alerts.router)
app.include_router(reports.router)
app.include_router(security_center.router)
app.include_router(automation.router)
