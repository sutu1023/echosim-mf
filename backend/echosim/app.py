import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import connect, database_path, health_failure_reason, initialize
from .observability import log_event, request_log
from .projects import router as project_router
from .demo import router as demo_router
from .evidence_api import router as evidence_router
from .graph import router as graph_router
from .environment import router as environment_router
from .runs import router as run_router
from .events_api import router as event_router
from .report import router as report_router
from .dialogue import router as dialogue_router
from .model import ChatModel


def create_app(db_path: Path | None = None, *, model=None):
    path = db_path if db_path is not None else database_path()

    @asynccontextmanager
    async def lifespan(app):
        initialize(path)
        yield

    api = FastAPI(title="EchoSim", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.state.db_path = path
    api.state.enqueue_hook = None
    api.state.model = model if model is not None else ChatModel()
    @api.middleware("http")
    async def same_origin_writes(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            configured = os.getenv("ECHOSIM_PUBLIC_ORIGIN")
            try:
                same_origin = origin == configured if configured else urlsplit(origin).netloc == request.url.netloc
            except ValueError:
                same_origin = False
            if not same_origin:
                return JSONResponse({"detail": {"code": "origin_rejected", "message": "请求来源无效。"}}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    api.middleware("http")(request_log)

    @api.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Validation errors may include an entire submitted password or model prompt.
        return JSONResponse({"detail": {"code": "invalid_input", "message": "输入格式不正确。"}}, status_code=422)


    @api.get("/health")
    def health(request: Request):
        try:
            with connect(path) as conn:
                conn.execute("SELECT value FROM runtime_meta WHERE name='schema'").fetchone()
            return {"service": "echosim-mf", "status": "ok", "database": "ok"}
        except sqlite3.Error as exc:
            log_event(
                "database_health_failed",
                request_id=request.state.request_id,
                error=exc.sqlite_errorname,
                reason=health_failure_reason(exc),
            )
            return JSONResponse({"service": "echosim-mf", "status": "unavailable", "database": "unavailable"}, status_code=503)

    api.include_router(project_router)
    api.include_router(demo_router)
    api.include_router(evidence_router)
    api.include_router(graph_router)
    api.include_router(environment_router)
    api.include_router(run_router)
    api.include_router(event_router)
    api.include_router(report_router)
    api.include_router(dialogue_router)

    frontend = Path(__file__).resolve().parents[2] / "frontend/dist"
    if frontend.is_dir():
        api.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return api


app = create_app()
