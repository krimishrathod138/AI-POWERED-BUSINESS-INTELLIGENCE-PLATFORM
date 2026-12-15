"""InsightIQ FastAPI application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import RequestLogMiddleware, configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.services import job_recovery

settings = get_settings()
configure_logging(settings.debug)
log = logging.getLogger("insightiq")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.environment == "production" and not settings.smtp_host:
        log.warning("SMTP_HOST is not set: password-reset emails cannot be sent in production")
    if settings.job_sweeper_enabled:
        job_recovery.start_sweeper()  # resumes imports interrupted by a restart
    yield
    job_recovery.stop_sweeper()


app = FastAPI(
    lifespan=lifespan,
    title="InsightIQ API",
    description="AI Business Intelligence & Predictive Analytics Platform. All endpoints live under /api/v1.",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestLogMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


FRAME_ANCESTORS = " ".join(o for o in settings.frame_ancestors.split() if o.startswith("https://")) or "'none'"
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
       f"img-src 'self' data: blob:; connect-src 'self'; frame-ancestors {FRAME_ANCESTORS}")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    if FRAME_ANCESTORS == "'none'":
        response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Content-Security-Policy", CSP)
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    # Log full error server-side, never leak internals to the client.
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}


# Single-container hosting: serve the built frontend (SPA) when STATIC_DIR points at it.
_static = Path(settings.static_dir).resolve() if settings.static_dir else None
if _static and (_static / "index.html").is_file():

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        target = (_static / path).resolve()
        if path and target.is_file() and target.is_relative_to(_static):
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cache})
        return FileResponse(_static / "index.html", headers={"Cache-Control": "no-cache"})
