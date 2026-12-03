import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import connect, database_path, health_failure_reason, initialize
from .observability import log_event, request_log


def create_app(db_path: Path | None = None):
    path = db_path if db_path is not None else database_path()

    @asynccontextmanager
    async def lifespan(app):
        initialize(path)
        yield

    api = FastAPI(title="EchoSim", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.state.db_path = path
    api.middleware("http")(request_log)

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

    frontend = Path(__file__).resolve().parents[2] / "frontend/dist"
    if frontend.is_dir():
        api.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return api


app = create_app()
