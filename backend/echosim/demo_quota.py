"""Admission and per-attempt accounting for a browser's private demo project."""

import time

TOKEN_LIMIT = 800_000
QUOTA_CODE = "demo_token_quota_exceeded"
QUOTA_MESSAGE = "体验项目的剩余额度不足以完成本次模型请求。仍可查看已有结果。"


class QuotaExceeded(Exception):
    code = QUOTA_CODE

    def __init__(self):
        super().__init__(QUOTA_MESSAGE)


def settle_expired(conn, project=None):
    # A lost receipt becomes an estimate. Its tokens remain unavailable, even if
    # another process is still waiting for the provider and settles it later.
    condition = "basis='reserved' AND expires_at <= ?"
    params = [time.time()]
    if project is not None:
        condition += " AND project_id=?"
        params.append(project)
    if conn.execute(f"SELECT 1 FROM demo_token_attempts WHERE {condition} LIMIT 1", params).fetchone():
        conn.execute(
            f"UPDATE demo_token_attempts SET basis='estimated', charged=reservation WHERE {condition}", params
        )


def balance(conn, project):
    settle_expired(conn, project)
    row = conn.execute(
        """SELECT COALESCE(SUM(charged), 0) AS used,
                  COALESCE(SUM(CASE WHEN basis='reserved' THEN reservation END), 0) AS reserved
           FROM demo_token_attempts WHERE project_id=?""",
        (project,),
    ).fetchone()
    return {
        "limit": TOKEN_LIMIT, "used": row["used"], "reserved": row["reserved"],
        "remaining": max(0, TOKEN_LIMIT - row["used"] - row["reserved"]),
    }


def is_demo(conn, project):
    return conn.execute("SELECT 1 FROM demo_visitors WHERE project_id=?", (project,)).fetchone() is not None


def check_queue_balance(conn, project):
    if is_demo(conn, project) and balance(conn, project)["remaining"] == 0:
        raise QuotaExceeded()


def reserve(conn, project, call_id, request_id, run_id, purpose, amount, timeout):
    conn.execute("BEGIN IMMEDIATE")
    if amount > balance(conn, project)["remaining"]:
        raise QuotaExceeded()
    conn.execute(
        """INSERT INTO demo_token_attempts(id,project_id,request_id,run_id,purpose,reservation,expires_at)
           VALUES (?,?,?,?,?,?,?)""",
        (call_id, project, request_id, run_id, purpose, amount, time.time() + timeout + 30),
    )


def settle(conn, call_id, tokens, *, unsent):
    if unsent:
        basis, charged = "unsent", 0
    elif tokens is None:
        basis, charged = "estimated", None
    else:
        basis, charged = "reported", tokens
    conn.execute(
        """UPDATE demo_token_attempts SET basis=?, charged=COALESCE(?, reservation)
           WHERE id=? AND basis IN ('reserved', 'estimated')""",
        (basis, charged, call_id),
    )
