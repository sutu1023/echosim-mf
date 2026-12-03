import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import connect, database_path, initialize


def create_app(db_path: Path | None = None):
    path = db_path if db_path is not None else database_path()

    @asynccontextmanager
    async def lifespan(app):
        initialize(path)
        yield

    api = FastAPI(title="EchoSim", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.state.db_path = path

    @api.get("/health")
    def health():
        try:
            with connect(path) as conn:
                conn.execute("SELECT value FROM runtime_meta WHERE name='schema'").fetchone()
            return {"service": "echosim-mf", "status": "ok", "database": "ok"}
        except sqlite3.Error:
            logging.getLogger("uvicorn.error").exception("database_health_failed")
            return JSONResponse({"service": "echosim-mf", "status": "unavailable", "database": "unavailable"}, status_code=503)

    frontend = Path(__file__).resolve().parents[2] / "frontend/dist"
    if frontend.is_dir():
        api.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return api


app = create_app()
