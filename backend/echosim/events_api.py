from fastapi import APIRouter, Query, Request

from .access import audit, error, project_for
from .db import connect
from .demo_quota import check_queue_balance
from .environment import snapshot
from .runs import check_demo_capacity, get_run
from .simulation import read_events

router = APIRouter(prefix="/api/v1/projects/{project_id}/runs/{run_id}")


@router.get("/events")
def events(request: Request, project_id: str, run_id: str, after: int = Query(0, ge=0)):
    project_for(request, project_id, "event.list")
    get_run(request.app.state.db_path, project_id, run_id)
    return read_events(request.app.state.db_path, project_id, run_id, after=after)


@router.get("/events/{event_id}")
def one_event(request: Request, project_id: str, run_id: str, event_id: str):
    project_for(request, project_id, "event.read")
    get_run(request.app.state.db_path, project_id, run_id)
    rows = read_events(request.app.state.db_path, project_id, run_id, event_id=event_id)
    if not rows:
        raise error(404, "event_not_found", "找不到本次运行的发言。")
    return rows[0]


@router.get("/replay")
def replay(request: Request, project_id: str, run_id: str):
    project_for(request, project_id, "run.replay")
    path = request.app.state.db_path
    run = get_run(path, project_id, run_id)
    if run["status"] != "completed":
        raise error(409, "run_incomplete", "运行完成后可回放完整记录。")
    return {
        "run": run,
        "environment": snapshot(path, project_id, run["environment_id"]),
        "events": read_events(path, project_id, run_id),
    }


@router.get("/propagation")
def propagation(request: Request, project_id: str, run_id: str, round_number: int = Query(alias="round", ge=1)):
    project_for(request, project_id, "run.propagation")
    path = request.app.state.db_path
    run = get_run(path, project_id, run_id)
    env = snapshot(path, project_id, run["environment_id"])
    if round_number > env["rounds"]:
        raise error(422, "invalid_round", "所选轮次超过本次运行的配置。")
    roles = {r["id"]: r for r in env["roles"]}
    events = []
    for row in read_events(path, project_id, run_id, through_round=round_number):
        role = roles[row["role_id"]]
        events.append({
            **{key: row[key] for key in ("id", "ordinal", "round", "platform", "kind", "text", "parent_id", "role_id", "category")},
            "identity": role["identity"], "graph_node": role.get("graph_node"), "source": role["source"],
        })
    return {"graph_version": env["graph_version"], "announcement": env["announcement"],
            "round": round_number, "rounds": env["rounds"], "events": events}


@router.post("/resume", status_code=202)
def resume(request: Request, project_id: str, run_id: str):
    user, _ = project_for(request, project_id, "run.resume", write=True)
    path = request.app.state.db_path
    get_run(path, project_id, run_id)
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM jobs WHERE run_id=? AND status='failed'", (run_id,)).fetchone():
            check_demo_capacity(conn, project_id, run_id)
            check_queue_balance(conn, project_id)
        changed = conn.execute(
            "UPDATE jobs SET status='queued',lease_owner=NULL,lease_until=0 WHERE run_id=? AND status='failed'",
            (run_id,),
        )
        if changed.rowcount:
            conn.execute(
                "UPDATE runs SET status='queued',error=NULL,error_code=NULL WHERE project_id=? AND id=?",
                (project_id, run_id),
            )
    audit(request, "run.resume", "accepted", user_id=user["id"], project_id=project_id)
    return get_run(path, project_id, run_id)
