import sqlite3
from uuid import uuid4
from fastapi import APIRouter, Header, Request
from pydantic import BaseModel, Field

from .access import audit, error, project_for
from .db import connect
from .demo_quota import check_queue_balance

router = APIRouter(prefix="/api/v1/projects/{project_id}/runs")
COLUMNS = "id AS run_id,project_id,environment_id,status,rounds,completed_steps,total_steps,error,error_code,created_at,updated_at"


class StartRun(BaseModel):
    environment_id: str = Field(min_length=1, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=120)


def get_run(path, project, run_id):
    with connect(path) as conn:
        row = conn.execute(
            f"SELECT {COLUMNS} FROM runs WHERE project_id=? AND id=?", (project, run_id)
        ).fetchone()
    if not row:
        raise error(404, "run_not_found", "找不到该项目的运行。")
    return dict(row)


def check_demo_capacity(conn, project, exclude=""):
    active = conn.execute(
        """SELECT r.id FROM runs r JOIN demo_visitors d ON d.project_id=r.project_id
           WHERE r.project_id=? AND r.status IN ('queued','running') AND r.id!=? LIMIT 1""", (project, exclude)
    ).fetchone()
    if active:
        raise error(409, "demo_run_active", "本体验项目已有推演在排队或执行中，请先查看其进度。")


def enqueue(path, project, snapshot_id, key, hook):
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        environment = conn.execute(
            """SELECT json_extract(content,'$.rounds') AS rounds, json_extract(content,'$.total_steps') AS total_steps
               FROM artifacts WHERE project_id=? AND id=?
                AND kind='environment' AND status='complete'""",
            (project, snapshot_id),
        ).fetchone()
        if not environment:
            raise error(404, "environment_not_found", "找不到该项目的环境快照。")
        previous = conn.execute(
            "SELECT id,environment_id FROM runs WHERE project_id=? AND idempotency_key=?",
            (project, key),
        ).fetchone()
        if previous:
            if previous["environment_id"] != snapshot_id:
                raise error(409, "idempotency_conflict", "该幂等键已用于其他环境快照。")
            return previous["id"], "duplicate"
        check_demo_capacity(conn, project)
        check_queue_balance(conn, project)
        run_id = uuid4().hex
        rounds = environment["rounds"]
        conn.execute(
            "INSERT INTO runs(id,project_id,environment_id,idempotency_key,rounds,total_steps) VALUES (?,?,?,?,?,?)",
            (run_id, project, snapshot_id, key, rounds, environment["total_steps"] or rounds * 4),
        )
        if hook:
            hook()
        conn.execute("INSERT INTO jobs(run_id) VALUES (?)", (run_id,))
    return run_id, "created"


@router.post("", status_code=202)
def start_run(
    request: Request,
    project_id: str,
    body: StartRun,
    idempotency_key: str | None = Header(default=None),
):
    user, _ = project_for(request, project_id, "run.enqueue", write=True)
    key = (idempotency_key or body.idempotency_key or "").strip()
    if not key or len(key) > 120:
        raise error(422, "idempotency_key_required", "请提供 1–120 字符的幂等键。")
    try:
        run_id, outcome = enqueue(
            request.app.state.db_path,
            project_id,
            body.environment_id,
            key,
            request.app.state.enqueue_hook,
        )
    except (sqlite3.Error, RuntimeError) as exc:
        audit(
            request,
            "run.enqueue",
            "rolled_back",
            user_id=user["id"],
            project_id=project_id,
        )
        raise error(
            503, "queue_unavailable", "本次提交已回滚，可使用同一操作重试。"
        ) from exc
    audit(request, "run.enqueue", outcome, user_id=user["id"], project_id=project_id)
    return get_run(request.app.state.db_path, project_id, run_id)


@router.get("")
def list_runs(request: Request, project_id: str):
    project_for(request, project_id, "run.list")
    with connect(request.app.state.db_path) as conn:
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM runs WHERE project_id=? ORDER BY created_at DESC,id DESC",
            (project_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{run_id}")
def read_run(request: Request, project_id: str, run_id: str):
    project_for(request, project_id, "run.read")
    return get_run(request.app.state.db_path, project_id, run_id)
