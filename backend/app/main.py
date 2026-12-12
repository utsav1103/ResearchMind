from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import load_settings
from app.core.logging import configure_logging
from app.db.connection import engine
from app.discovery.documents import router as documents_router
from app.discovery.library import router as library_router
from app.discovery.routes import router as discovery_router
from app.research.labels import router as labels_router
from app.research.routes import router as research_router
from app.security.routes import router as identity_router

settings = load_settings()
logger = configure_logging(settings.log_level)

app = FastAPI(title="ResearchMind-AI", version="0.1.0")
schema_head = ScriptDirectory(str(Path(__file__).resolve().parents[1] / "alembic")).get_current_head()


@app.middleware("http")
async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = str(uuid4())
    request.state.request_id = request_id
    started = perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001 - sanitize unexpected request failures.
        logger.error("request_failed", extra={"request_id": request_id, "status_code": 500,
                     "duration_ms": round((perf_counter() - started) * 1000, 2)})
        response = JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": "Internal error", "request_id": request_id}})
    logger.info("request_completed", extra={"request_id": request_id,
                "status_code": response.status_code,
                "duration_ms": round((perf_counter() - started) * 1000, 2)})
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health", responses={503: {"description": "Database or schema not ready"}})
def health() -> JSONResponse:
    database = "unavailable"
    migrations = "not_checked"
    try:
        with engine().connect() as connection:
            database = "connected"
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
            if not revision:
                migrations = "uninitialized"
            elif revision != schema_head:
                migrations = "out_of_date"
            else:
                migrations = "current"
    except (KeyError, ValueError, ImportError):
        database = "misconfigured"
    except SQLAlchemyError as exc:
        # PostgreSQL undefined_table means the connection succeeded on an empty database.
        if getattr(getattr(exc, "orig", None), "sqlstate", None) == "42P01":
            migrations = "uninitialized"
        else:
            database = "unavailable"

    ready = database == "connected" and migrations == "current"
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "service": app.title,
            "version": app.version,
            "phase": "research",
            "checks": {"api": "alive", "database": database, "migrations": migrations},
        },
    )


app.include_router(identity_router)
app.include_router(discovery_router)
app.include_router(library_router)
app.include_router(documents_router)
app.include_router(research_router)
app.include_router(labels_router)


def error_response(request: Request, status: int, code: str, message: str, headers: Mapping[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={'error': {'code': code, 'message': message, 'request_id': request.state.request_id}}, headers=dict(headers) if headers else None)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(request, 422, 'invalid_request', 'Request validation failed')


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return error_response(request, exc.status_code, f'http_{exc.status_code}', 'Request rejected', exc.headers)


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return error_response(request, 503, 'database_unavailable', 'Database unavailable')
