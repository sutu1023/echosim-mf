"""First-party authorization of a single Pages tab, bound to its existing IP session."""
import base64
import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .access import error, token_hash, user_for
from .db import connect

router = APIRouter(prefix="/api/v1/auth/workspace")
CODE_SECONDS = 90
TOKEN_SECONDS = 30 * 60
Verifier = Annotated[str, StringConstraints(min_length=43, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$")]
Nonce = Annotated[str, StringConstraints(min_length=22, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")]


def pages_settings():
    url = os.getenv("ECHOSIM_PAGES_URL", "https://sutu1023.github.io/echosim-mf/")
    parts = urlsplit(url)
    local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if (not parts.hostname or parts.username is not None or parts.password is not None
        or parts.query or parts.fragment or not parts.path.endswith("/")
        or parts.scheme != "https" and not (local and parts.scheme == "http")):
        raise ValueError("ECHOSIM_PAGES_URL 须为完整 HTTPS 工作台根路径，本机可使用 HTTP。")
    return url, f"{parts.scheme}://{parts.netloc}"


class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    redirect_uri: str = Field(max_length=1024)
    state: Nonce


class Authorization(Transaction):
    code_challenge: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    code_challenge_method: Literal["S256"]
    expected_user_id: str | None = Field(default=None, max_length=80)


class Exchange(Transaction):
    code: Nonce
    code_verifier: Verifier


@router.get("/config")
def config(request: Request):
    return {"redirect_uri": request.app.state.pages_url}


@router.post("/authorize")
def authorize(body: Authorization, request: Request):
    if (request.headers.get("origin") != request.state.api_origin
            or request.headers.get("authorization") or body.redirect_uri != request.app.state.pages_url):
        raise error(403, "authorization_origin", "授权须从指定的原站窗口发起。")
    user = user_for(request, "workspace.authorize")
    if body.expected_user_id is not None and body.expected_user_id != user["id"]:
        raise error(409, "session_changed", "原站身份已更改，请重新确认授权。")
    now = int(time.time())
    code = secrets.token_urlsafe(32)
    with connect(request.app.state.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        session = conn.execute(
            "SELECT expires_at FROM sessions WHERE token_hash=? AND expires_at>?",
            (request.state.session_hash, now),
        ).fetchone()
        if not session:
            raise error(401, "unauthenticated", "原站会话已过期，请重新登录。")
        conn.execute("DELETE FROM workspace_codes WHERE expires_at<=?", (now,))
        conn.execute("INSERT INTO workspace_codes VALUES (?,?,?,?,?,?)", (
            token_hash(code), request.state.session_hash, body.redirect_uri, token_hash(body.state),
            body.code_challenge, min(now + CODE_SECONDS, session["expires_at"]),
        ))
    return {"code": code, "state": body.state}


@router.post("/token")
def exchange(body: Exchange, request: Request):
    settings = request.app.state
    if request.headers.get("origin") != settings.pages_origin or body.redirect_uri != settings.pages_url:
        raise error(403, "authorization_origin", "工作台授权来源或返回地址无效。")
    code_hash = token_hash(body.code)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(body.code_verifier.encode()).digest()).rstrip(b"=").decode()
    with connect(settings.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        grant = conn.execute(
            """SELECT c.*,s.expires_at AS session_expires FROM workspace_codes c
               JOIN sessions s ON s.token_hash=c.session_hash
               WHERE c.code_hash=? AND c.redirect_uri=? AND c.state_hash=? AND c.expires_at>? AND s.expires_at>?""",
            (code_hash, body.redirect_uri, token_hash(body.state), now, now),
        ).fetchone()
        if not grant or not hmac.compare_digest(grant["challenge"], challenge):
            raise error(400, "invalid_grant", "授权已失效或校验失败，请重新授权。")
        token = secrets.token_urlsafe(32)
        expires = min(grant["session_expires"], now + TOKEN_SECONDS)
        conn.execute("DELETE FROM workspace_codes WHERE code_hash=?", (code_hash,))
        conn.execute("DELETE FROM workspace_tokens WHERE expires_at<=?", (now,))
        conn.execute("INSERT INTO workspace_tokens VALUES (?,?,?,?)", (
            token_hash(token), grant["session_hash"], settings.pages_origin, expires,
        ))
    return {"access_token": token, "token_type": "Bearer", "expires_in": expires - now}
