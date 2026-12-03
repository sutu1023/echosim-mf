from fastapi import APIRouter, Request

from .access import error, project_for
from .runs import get_run
from .simulation import read_events

router = APIRouter(prefix="/api/v1/projects/{project_id}/runs/{run_id}")


@router.get("/events")
def events(request: Request, project_id: str, run_id: str):
    project_for(request, project_id, "event.list")
    get_run(request.app.state.db_path, project_id, run_id)
    return read_events(request.app.state.db_path, project_id, run_id)


@router.get("/events/{event_id}")
def one_event(request: Request, project_id: str, run_id: str, event_id: str):
    project_for(request, project_id, "event.read")
    get_run(request.app.state.db_path, project_id, run_id)
    rows = read_events(request.app.state.db_path, project_id, run_id)
    event = next((e for e in rows if e["id"] == event_id), None)
    if not event:
        raise error(404, "event_not_found", "找不到本次运行的发言。")
    return event
