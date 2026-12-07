"""Issue ordinary sessions for the two identities of one private browser workspace."""

import secrets
import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from .access import (
    COOKIE,
    audit,
    error,
    issue_session,
    password_hash,
    secure_cookie,
    set_session,
    token_hash,
)
from .db import connect
from .demo_template import install, read_template
from .evidence import FIXTURES

router = APIRouter(prefix="/api/v1/auth/demo")
VISITOR = "echosim_demo_visitor"


class DemoLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["analyst", "reviewer"]


@router.post("/visitor", status_code=204)
def bind_browser(request: Request):
    path = request.app.state.db_path
    token = request.cookies.get(VISITOR, "")
    with connect(path) as conn:
        if (
            not token
            or not conn.execute(
                "SELECT 1 FROM demo_visitors WHERE token_hash=?", (token_hash(token),)
            ).fetchone()
        ):
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO demo_visitors(token_hash) VALUES (?)", (token_hash(token),)
            )
    response = Response(status_code=204)
    response.set_cookie(
        VISITOR,
        token,
        max_age=365 * 86400,
        httponly=True,
        secure=secure_cookie(request),
        samesite="strict",
    )
    return response


@router.post("")
def demo_login(request: Request, response: Response, body: DemoLogin):
    path = request.app.state.db_path
    binding = token_hash(request.cookies.get(VISITOR, ""))
    query = "SELECT * FROM demo_visitors WHERE token_hash=?"
    with connect(path) as conn:
        row = conn.execute(query, (binding,)).fetchone()
    if not row:
        raise error(409, "demo_binding_required", "请从登录页建立本浏览器的体验入口。")
    try:
        sample = (
            None
            if row["project_id"]
            else read_template(getattr(request.app.state, "demo_fixtures", FIXTURES))
        )
        with connect(path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(query, (binding,)).fetchone()
            if not row["project_id"]:
                project, analyst, reviewer = (uuid4().hex for _ in range(3))
                conn.execute(
                    "INSERT INTO projects(id,name) VALUES (?,?)",
                    (project, "武汉大学 · 舆情推演体验"),
                )
                for role, uid, name in [
                    ("analyst", analyst, "体验分析员"),
                    ("reviewer", reviewer, "体验复核员"),
                ]:
                    # Random undisclosed login secret; visitor endpoints own all role selection.
                    stored = password_hash(
                        secrets.token_urlsafe(32), secrets.token_bytes(16)
                    )
                    conn.execute(
                        "INSERT INTO users VALUES (?,?,?,?,?)",
                        (uid, "demo-" + uid, name, role, stored),
                    )
                    conn.execute(
                        "INSERT INTO members VALUES (?,?,?)", (project, uid, role)
                    )
                run = install(conn, project, analyst, sample)
                conn.execute(
                    "UPDATE demo_visitors SET project_id=?,analyst_id=?,reviewer_id=?,run_id=? WHERE token_hash=?",
                    (project, analyst, reviewer, run, binding),
                )
                row = conn.execute(query, (binding,)).fetchone()
            user_id = row[body.role + "_id"]
            # This browser has only one active demo identity. Also rotate a prior ordinary login cookie.
            conn.execute(
                "DELETE FROM sessions WHERE user_id IN (?,?) OR token_hash=?",
                (
                    row["analyst_id"],
                    row["reviewer_id"],
                    token_hash(request.cookies.get(COOKIE, "")),
                ),
            )
            token = issue_session(conn, user_id)
            user = dict(
                conn.execute(
                    "SELECT id,username,display_name,role FROM users WHERE id=?",
                    (user_id,),
                ).fetchone()
            )
    except (
        ValueError,
        OSError,
        EOFError,
        KeyError,
        TypeError,
        IndexError,
        RuntimeError,
        HTTPException,
        sqlite3.Error,
    ) as exc:
        audit(request, "demo.login", "template_unavailable")
        raise error(
            503, "demo_unavailable", "体验案例暂时无法载入，可以重新尝试。"
        ) from exc
    set_session(request, response, token)
    audit(
        request, "demo.login", "success", user_id=user_id, project_id=row["project_id"]
    )
    user.update(demo_project_id=row["project_id"], demo_run_id=row["run_id"])
    return {"user": user, "project_id": row["project_id"], "run_id": row["run_id"]}
