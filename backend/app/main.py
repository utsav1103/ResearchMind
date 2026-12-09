from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import load_settings
from app.core.logging import configure_logging

settings = load_settings()
logger = configure_logging(settings.log_level)

app = FastAPI(title="ResearchMind-AI", version="0.1.0")


@app.middleware("http")
async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = str(uuid4())
    request.state.request_id = request_id
    started = perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.error("request_failed", extra={"request_id": request_id, "status_code": 500,
                     "duration_ms": round((perf_counter() - started) * 1000, 2)})
        raise
    logger.info("request_completed", extra={"request_id": request_id,
                "status_code": response.status_code,
                "duration_ms": round((perf_counter() - started) * 1000, 2)})
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready")
def ready() -> JSONResponse:
    # Infrastructure is not provisioned in the foundation checkpoint.
    return JSONResponse(
        status_code=503,
        content={"status": "not_ready", "reason": "infrastructure_not_configured"},
    )


@app.get("/api/v1/status")
def status() -> dict[str, str]:
    return {"version": "0.1.0", "phase": "foundation", "status": "incomplete"}
