import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import connect, database_path, health_failure_reason, initialize
from .demo_quota import QuotaExceeded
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
from .workspace_auth import pages_settings, router as workspace_router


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
    api.state.pages_url, api.state.pages_origin = pages_settings()
    @api.middleware("http")
    async def same_origin_writes(request: Request, call_next):
        origin = request.headers.get("origin")
        path = request.url.path
        request.state.api_origin = os.getenv("ECHOSIM_PUBLIC_ORIGIN") or str(request.base_url).rstrip("/")
        if origin and path.startswith("/api/") and origin != request.state.api_origin:
            pages = origin == api.state.pages_origin
            allowed_auth = {"/api/v1/auth/me", "/api/v1/auth/logout", "/api/v1/auth/workspace/token"}
            if not pages or (path.startswith("/api/v1/auth/") and path not in allowed_auth):
                return JSONResponse({"detail": {"code": "origin_rejected", "message": "请求来源无效。"}},
                                    status_code=403, headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    api.add_middleware(CORSMiddleware, allow_origins=[api.state.pages_origin],
                       allow_methods=["GET", "HEAD", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])
    api.middleware("http")(request_log)

    @api.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Validation errors may include an entire submitted password or model prompt.
        return JSONResponse({"detail": {"code": "invalid_input", "message": "输入格式不正确。"}}, status_code=422)

    @api.exception_handler(QuotaExceeded)
    async def quota_exceeded(request: Request, exc: QuotaExceeded):
        return JSONResponse({"detail": {"code": exc.code, "message": str(exc)}}, status_code=429)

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
    api.include_router(workspace_router)
    api.include_router(evidence_router)
    api.include_router(graph_router)
    api.include_router(environment_router)
    api.include_router(run_router)
    api.include_router(event_router)
    api.include_router(report_router)
    api.include_router(dialogue_router)

    frontend = Path(__file__).resolve().parents[2] / "frontend/dist"
    @api.get("/auth/workspace", include_in_schema=False)
    def workspace_window():
        return FileResponse(frontend / "index.html", headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
        })

    if frontend.is_dir():
        api.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return api


app = create_app()
