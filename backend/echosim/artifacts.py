import json
from uuid import uuid4

from .access import error
from .db import connect
from .demo_quota import QuotaExceeded
from .model import ModelFailure


def stage(path, project_id, kind, scope=""):
    with connect(path) as conn:
        params = (project_id, kind, scope)
        recent = conn.execute(
            """SELECT id,status,model,request_id,error,created_at FROM artifacts
                WHERE project_id=? AND kind=? AND scope=? ORDER BY rowid DESC LIMIT 1""",
            params,
        ).fetchone()
        success = conn.execute(
            """SELECT id,model,content FROM artifacts WHERE project_id=? AND kind=? AND scope=?
                AND status='complete' ORDER BY rowid DESC LIMIT 1""",
            params,
        ).fetchone()
    return {
        "status": recent["status"] if recent else "empty",
        "attempt": dict(recent) if recent else None,
        "version_id": success["id"] if success else None,
        "model": success["model"] if success else None,
        "content": json.loads(success["content"]) if success else None,
    }


def generate(request, project, kind, build, scope=""):
    path, model = request.app.state.db_path, request.app.state.model
    version, request_id = uuid4().hex, request.state.request_id
    with connect(path) as conn:
        conn.execute(
            "INSERT INTO artifacts(id,project_id,kind,scope,status,model,request_id) VALUES (?,?,?,?,'running',?,?)",
            (version, project, kind, scope, model.name, request_id),
        )
    try:
        content = build(model, request_id)
    except (ModelFailure, QuotaExceeded) as exc:
        with connect(path) as conn:
            conn.execute(
                "UPDATE artifacts SET status='failed',error=? WHERE id=?",
                (str(exc), version),
            )
        if isinstance(exc, QuotaExceeded):
            raise
        raise error(
            504 if exc.code in {"model_timeout", "tool_timeout"} else 502,
            exc.code,
            str(exc),
        ) from exc
    except Exception:
        with connect(path) as conn:
            conn.execute(
                "UPDATE artifacts SET status='failed',error=? WHERE id=?",
                ("生成未完成，可重新尝试。", version),
            )
        raise
    with connect(path) as conn:
        conn.execute(
            "UPDATE artifacts SET status='complete',content=? WHERE id=?",
            (json.dumps(content, ensure_ascii=False), version),
        )
        attempt = conn.execute(
            "SELECT id,status,model,request_id,error,created_at FROM artifacts WHERE id=?",
            (version,),
        ).fetchone()
    return {
        "status": "complete",
        "attempt": dict(attempt),
        "version_id": version,
        "model": model.name,
        "content": content,
    }


def require_text(item, key, maximum=600):
    value = item.get(key) if isinstance(item, dict) else None
    if not isinstance(value, str) or not (1 <= len(value.strip()) <= maximum):
        raise ModelFailure("invalid_output", "模型返回的文本或结构不符合要求。")
    return value.strip()
