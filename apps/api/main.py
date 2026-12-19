"""
FastAPI application entry point for AMYPO Backend API.

Includes:
- Explicit env-configured CORS allowlist (never credentialed wildcard)
- Security response headers
- Request body size limit middleware
- Optional sliding-window rate limiting
- Structured request logging with X-Request-Id
- Safe global exception handler (no tracebacks or secrets leaked)
"""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from apps.api.database import Base, _run_migrations, engine
from apps.api.routes import router as api_router
from apps.orchestrator.jobs import recover_orphaned_jobs
from packages.common.config import settings

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("amypo.api")

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _run_migrations()
    recover_orphaned_jobs()
    logger.info(
        "AMYPO API started: env=%s llm_provider=%s emb_provider=%s auth_enabled=%s cors_origins=%d",
        settings.app_env,
        settings.llm_provider,
        settings.embedding_provider,
        settings.auth_enabled,
        len(settings.cors_origins),
    )
    yield


app = FastAPI(
    title="AMYPO API",
    description=(
        "Unified Educational Intelligence Platform — PS8 Question Variation Generation, "
        "RAG Evidence Provenance, and PS2 Hallucination Detection."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-Id"],
    expose_headers=[
        "X-Request-Id",
        "X-AMYPO-Run-Id",
        "X-AMYPO-Status",
        "X-AMYPO-Accepted-Count",
        "X-AMYPO-Rejected-Count",
        "X-AMYPO-Verification-Status",
    ],
)


@app.middleware("http")
async def security_and_observability_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or str(uuid4())
    start = time.perf_counter()

    # Body size guard (check Content-Length header early when supplied)
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.max_request_body_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request payload exceeds maximum allowed size.", "request_id": request_id},
                    headers={"X-Request-Id": request_id},
                )
        except ValueError:
            pass

    # Optional lightweight per-client rate limiting
    if settings.rate_limit_enabled and request.url.path != "/api/v1/health":
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - 60.0
        bucket = _RATE_BUCKETS[client_ip]
        while bucket and bucket[0] < window_start:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please retry shortly.", "request_id": request_id},
                headers={"X-Request-Id": request_id, "Retry-After": "60"},
            )
        bucket.append(now)

    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

    response.headers["X-Request-Id"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

    logger.info(
        "http_request method=%s path=%s status=%d duration_ms=%.2f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    request_id = request.headers.get("X-Request-Id") or str(uuid4())
    logger.exception("unhandled_exception path=%s request_id=%s", request.url.path, request_id)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred.", "request_id": request_id},
        headers={"X-Request-Id": request_id},
    )


app.include_router(api_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("apps.api.main:app", host="0.0.0.0", port=8000, reload=True)
