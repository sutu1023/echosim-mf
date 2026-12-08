from uuid import uuid4

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated

from .access import COOKIE, audit, authenticate, error, project_for, secure_cookie, set_session, token_hash, user_for
from .db import connect
from .demo_quota import balance

router = APIRouter(prefix="/api/v1")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Credentials(BaseModel):
    username: Name
    password: str = Field(min_length=1, max_length=128)


class ProjectName(BaseModel):
    name: Name


class Reviewer(BaseModel):
    username: Name


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response):
    previous_token = request.cookies.get(COOKIE)
    if previous_token:
        with connect(request.app.state.db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(previous_token),))
    result = authenticate(request.app.state.db_path, body.username, body.password)
    if result is None:
        audit(request, "session.login", "invalid_credentials")
        failure = JSONResponse({"detail": {"code": "invalid_credentials", "message": "账号或密码不正确。"}}, status_code=401)
        if previous_token:
            failure.delete_cookie(COOKIE, secure=secure_cookie(request), httponly=True, samesite="strict")
        return failure
    token, user = result
    set_session(request, response, token)
    audit(request, "session.login", "success", user_id=user["id"])
    return user


@router.get("/auth/me")
def me(request: Request):
    return user_for(request)


@router.post("/auth/logout", status_code=204)
def logout(request: Request):
    user = user_for(request, "session.logout")
    with connect(request.app.state.db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (request.state.session_hash,))
    audit(request, "session.logout", "success", user_id=user["id"])
    response = Response(status_code=204)
    if not request.headers.get("authorization"):
        response.delete_cookie(COOKIE, secure=secure_cookie(request), httponly=True, samesite="strict")
    return response


@router.get("/projects")
def projects(request: Request):
    user = user_for(request, "project.list")
    with connect(request.app.state.db_path) as conn:
        rows = conn.execute(
            """SELECT p.id,p.name,p.created_at,m.role FROM projects p JOIN members m ON p.id=m.project_id
               LEFT JOIN demo_visitors d ON d.project_id=p.id WHERE m.user_id=? AND COALESCE(d.project_id,'')=?
               ORDER BY p.created_at DESC, p.id""", (user["id"],user.get("demo_project_id","")),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/projects", status_code=201)
def create(body: ProjectName, request: Request):
    user = user_for(request, "project.create")
    if user["role"] != "analyst":
        audit(request, "project.create", "forbidden", user_id=user["id"])
        raise error(403, "read_only", "仅分析员可创建项目。")
    if user.get("demo_project_id"):
        audit(request, "project.create", "forbidden", user_id=user["id"])
        raise error(403, "demo_project_only", "体验分析员可在自己的案例项目中启动推演。")
    project_id = uuid4().hex
    with connect(request.app.state.db_path) as conn:
        conn.execute("INSERT INTO projects(id,name) VALUES (?,?)", (project_id, body.name))
        conn.execute("INSERT INTO members VALUES (?,?,?)", (project_id, user["id"], "analyst"))
        created = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    audit(request, "project.create", "success", user_id=user["id"], project_id=project_id)
    return {**dict(created), "role": "analyst"}


@router.get("/projects/{project_id}")
def detail(request: Request, project_id: str):
    user, project = project_for(request, project_id, "project.read")
    audit(request, "project.read", "success", user_id=user["id"], project_id=project_id)
    if project.get("demo_run_id"):
        with connect(request.app.state.db_path) as conn:
            project["demo_token_quota"] = balance(conn, project_id)
    return project


@router.patch("/projects/{project_id}")
def rename(request: Request, project_id: str, body: ProjectName):
    user, project = project_for(request, project_id, "project.rename", write=True)
    with connect(request.app.state.db_path) as conn:
        conn.execute("UPDATE projects SET name=? WHERE id=?", (body.name, project_id))
        if project.get("demo_run_id"):
            project["demo_token_quota"] = balance(conn, project_id)
    audit(request, "project.rename", "success", user_id=user["id"], project_id=project_id)
    return {**project, "name": body.name}


@router.post("/projects/{project_id}/reviewers", status_code=201)
def share(request: Request, project_id: str, body: Reviewer):
    user, _ = project_for(request, project_id, "project.share", write=True)
    with connect(request.app.state.db_path) as conn:
        reviewer = conn.execute(
            """SELECT u.id,u.display_name FROM users u LEFT JOIN demo_visitors d ON d.reviewer_id=u.id
               WHERE u.username=? AND u.role='reviewer' AND COALESCE(d.project_id,'')=?""",
            (body.username,user.get("demo_project_id",""))).fetchone()
        if reviewer:
            conn.execute("INSERT OR IGNORE INTO members VALUES (?,?,?)", (project_id, reviewer["id"], "reviewer"))
    if not reviewer:
        audit(request, "project.share", "unavailable_reviewer", user_id=user["id"], project_id=project_id)
        raise error(404, "reviewer_not_found", "未找到可授权的复核员账号。")
    audit(request, "project.share", "success", user_id=user["id"], project_id=project_id)
    return {"display_name": reviewer["display_name"], "role": "reviewer"}
