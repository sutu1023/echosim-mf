import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, Request

from .db import connect
from .observability import log_event

COOKIE = "echosim_mf_session"
SESSION_LIFETIME = 12 * 60 * 60


def error(status: int, code: str, message: str):
    return HTTPException(status, detail={"code": code, "message": message})


def password_hash(password: str, salt: bytes) -> str:
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def provision_user(path: Path, username: str, display_name: str, role: str, password: str) -> str:
    username = username.strip()
    display_name = display_name.strip()
    if not (1 <= len(username) <= 80 and 1 <= len(display_name) <= 80 and 10 <= len(password) <= 128):
        raise ValueError("账号和显示名为 1–80 个字符，密码为 10–128 个字符")
    if role not in {"analyst", "reviewer"}:
        raise ValueError("角色须为 analyst 或 reviewer")
    user_id = uuid4().hex
    with connect(path) as conn:
        conn.execute("INSERT INTO users VALUES (?,?,?,?,?)", (
            user_id, username, display_name, role, password_hash(password, secrets.token_bytes(16)),
        ))
    return user_id


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_session(conn, user_id):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
    conn.execute("INSERT INTO sessions VALUES (?,?,?)", (token_hash(token), user_id, now + SESSION_LIFETIME))
    return token


def set_session(request, response, token):
    response.set_cookie(COOKIE, token, max_age=SESSION_LIFETIME, httponly=True, secure=secure_cookie(request), samesite="strict")


def authenticate(path: Path, username: str, password: str):
    with connect(path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone()
        stored = row["password_hash"] if row else "00" * 16 + ":" + "00" * 64
        salt = bytes.fromhex(stored.split(":", 1)[0])
        matches = hmac.compare_digest(stored, password_hash(password, salt))
        if not row or not matches:
            return None
        token = issue_session(conn, row["id"])
    return token, {key: row[key] for key in ("id", "username", "display_name", "role")}


def audit(request: Request, operation: str, result: str, *, user_id=None, project_id=None):
    fields = (request.state.request_id, operation, user_id, project_id, result)
    with connect(request.app.state.db_path) as conn:
        conn.execute("INSERT INTO audit_events(request_id,operation,user_id,project_id,result) VALUES (?,?,?,?,?)", fields)
    log_event(operation, request_id=fields[0], user_id=user_id, project_id=project_id, result=result)


def user_for(request: Request, operation: str = "session.read", project_id: str | None = None):
    now = int(time.time())
    authorization = request.headers.get("authorization", "")
    origin = request.headers.get("origin")
    with connect(request.app.state.db_path) as conn:
        if authorization or origin == request.app.state.pages_origin:
            session = None
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() == "bearer" and token and origin == request.app.state.pages_origin:
                session = conn.execute(
                    "SELECT session_hash FROM workspace_tokens WHERE token_hash=? AND origin=? AND expires_at>?",
                    (token_hash(token), origin, now),
                ).fetchone()
            session_hash = session["session_hash"] if session else ""
        else:
            session_hash = token_hash(request.cookies.get(COOKIE, ""))
        row = conn.execute(
            """SELECT u.id,u.username,u.display_name,u.role,d.project_id AS demo_project_id,d.run_id AS demo_run_id
               FROM users u JOIN sessions s ON s.user_id=u.id LEFT JOIN demo_visitors d ON d.analyst_id=u.id OR d.reviewer_id=u.id
               WHERE s.token_hash=? AND s.expires_at>?""",
            (session_hash, now),
        ).fetchone()
    if not row:
        audit(request, operation, "unauthenticated", project_id=project_id)
        raise error(401, "unauthenticated", "请先登录。")
    request.state.session_hash = session_hash
    return {k: v for k, v in dict(row).items() if v is not None}


def project_for(request: Request, project_id: str, operation: str, *, write: bool = False):
    user = user_for(request, operation, project_id)
    with connect(request.app.state.db_path) as conn:
        row = conn.execute(
            """SELECT p.id,p.name,p.created_at,m.role,d.run_id AS demo_run_id FROM projects p JOIN members m ON m.project_id=p.id
               LEFT JOIN demo_visitors d ON d.project_id=p.id WHERE p.id=? AND m.user_id=?
               AND COALESCE(d.project_id,'')=?""", (project_id, user["id"], user.get("demo_project_id","")),
        ).fetchone()
    if not row:
        audit(request, operation, "not_found", user_id=user["id"], project_id=project_id)
        raise error(404, "not_found", "找不到该项目或资源。")
    if write and row["role"] != "analyst":
        audit(request, operation, "forbidden", user_id=user["id"], project_id=project_id)
        raise error(403, "read_only", "复核员仅有读取权限。")
    return user, {k:v for k,v in dict(row).items() if v is not None}


def secure_cookie(request: Request) -> bool:
    setting = os.getenv("ECHOSIM_SECURE_COOKIES")
    if setting is not None:
        return setting.strip().lower() in {"true", "1", "yes"}
    return request.url.scheme == "https"
