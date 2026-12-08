"""Execute one immutable simulation decision at a time and checkpoint its evidence."""

import json
import time
from contextlib import contextmanager
from threading import Event, Thread
from uuid import uuid4

from .artifacts import require_text
from .db import connect
from .demo_quota import QuotaExceeded
from .environment import snapshot
from .model import ModelFailure, ask, ask_json
from .observability import log_event

ACTIONS = {"shortpost": ("post", "repost"), "forum": ("thread", "reply")}
PLATFORM_ACTIONS = {"shortpost": ("post", "repost", "comment"), "forum": ("thread", "reply")}
DECISION_PROMPT = """你是高校舆情反事实推演中给定的合成角色。阅读假设公告、材料摘要、自己先前动作以及同平台可见的模拟发言，从角色立场写 35–100 字的一次模拟回应。
使用给定 role_id、platform 和允许动作 action，勿假冒真实个人。转发/回复必须从 eligible_parents 选一条编号，回应其中的具体观点；原创和主题用 null。
只输出 {"role_id":"角色代码","platform":"平台代码","action":"动作代码","parent":null,"text":"中文发言"}。"""
CHOICE_PROMPT = """你正在高校舆情反事实推演中扮演一个合成角色。公告是假设，材料是背景，历史发言是模拟记录。
结合给定画像的关注点、关联议题和自己先前的动作，在 allowed_actions 中选一个符合当下讨论的动作。
短帖平台可发原创 post、转发 repost 或评论 comment；论坛可发主题 thread 或回复 reply。
先比较行动动机：本角色有尚未展开的材料或新议题时独立原创或发起主题；短帖中的一则观点值得传给自己的群体时选 repost，并说明转发缘由；
有明确问题、异议或可补充的信息才选择 comment 或 reply。回应可继续已有讨论串。结合 platform_recent_actions 避免在讨论中反复做同一种回应，
让每次行动契合此角色的职责和表达目标。原创或主题的 parent 是 null，
其余动作从 eligible_parents 中选一个确切代号。用 35–100 字写出该角色会说的新内容，不冒用真实人物的口吻。
仅返回 {"role_id":"给定编号","platform":"给定平台","action":"所选动作","parent":null,"text":"中文发言"}。"""


def claim(path, owner, lease_seconds):
    now = time.time()
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        job = conn.execute(
            """SELECT j.run_id,r.project_id,r.environment_id,r.completed_steps,r.total_steps FROM jobs j
             JOIN runs r ON r.id=j.run_id WHERE j.status='queued' OR (j.status='running' AND (j.lease_owner=? OR j.lease_until<=?))
             ORDER BY r.created_at,r.id LIMIT 1""",
            (owner, now),
        ).fetchone()
        if not job:
            return None
        conn.execute(
            "UPDATE jobs SET status='running',lease_owner=?,lease_until=?,attempts=attempts+1 WHERE run_id=?",
            (owner, now + lease_seconds, job["run_id"]),
        )
        conn.execute(
            "UPDATE runs SET status='running',error=NULL,error_code=NULL WHERE id=?", (job["run_id"],)
        )
    return dict(job)


def read_events(path, project, run_id, *, platform=None, after=0, event_id=None, through_round=None):
    conditions, params = ["r.project_id=?", "r.id=?", "e.ordinal>?"], [project, run_id, after]
    if platform:
        conditions.append("e.platform=?")
        params.append(platform)
    if event_id:
        conditions.append("e.id=?")
        params.append(event_id)
    if through_round is not None:
        conditions.append("e.round<=?")
        params.append(through_round)
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT e.* FROM events e JOIN runs r ON r.id=e.run_id WHERE "
            + " AND ".join(conditions)
            + " ORDER BY e.ordinal",
            params,
        ).fetchall()
    events = []
    for row in rows:
        event = dict(row)
        event["visible_ids"] = json.loads(event["visible_ids"])
        event["memory_ids"] = json.loads(event["memory_ids"])
        event["content_kind"] = "simulated"
        events.append(event)
    return events


def bounded_history(path, job, platform, actor):
    # Select only the actual visible messages. These exact IDs define subsequent interview scope.
    run, before = job["run_id"], job["completed_steps"] + 1
    columns = "id,ordinal,role_id,category,kind,text"
    with connect(path) as conn:
        recent = conn.execute(
            f"SELECT {columns} FROM events WHERE run_id=? AND platform=? AND ordinal<? ORDER BY ordinal DESC LIMIT 8",
            (run, platform, before),
        ).fetchall()
        related = conn.execute(
            f"""SELECT {columns} FROM events WHERE run_id=? AND platform=? AND ordinal<? AND source_id=?
                ORDER BY ordinal DESC LIMIT 3""", (run, platform, before, actor["source"]["id"]),
        ).fetchall()
        memory = conn.execute(
            f"SELECT {columns} FROM events WHERE run_id=? AND role_id=? AND ordinal<? ORDER BY ordinal DESC LIMIT 4",
            (run, actor["id"], before),
        ).fetchall()
    visible = {row["ordinal"]: row for row in [*recent, *related]}
    return [visible[pos] for pos in sorted(visible)], list(reversed(memory))


def decision_context(path, job):
    env = snapshot(path, job["project_id"], job["environment_id"])
    pos = job["completed_steps"]
    modern = env.get("schedule_version") == 2
    slots = env.get("steps_per_platform", 2)
    per_round = slots * len(env["platforms"])
    round_index = pos // per_round
    platform_index = (pos % per_round) // slots
    slot = pos % slots
    platform = env["platforms"][platform_index]
    actor_index = pos if modern else round_index * 2 + platform_index * 2 + slot
    actor = env["roles"][actor_index % len(env["roles"])]
    if modern:
        visible, memory = bounded_history(path, job, platform, actor)
    else:
        previous = read_events(path, job["project_id"], job["run_id"])
        visible = [e for e in previous if e["platform"] == platform]
        memory = [e for e in previous if e["role_id"] == actor["id"]]
    original, react = ACTIONS[platform]
    targets = {
        f"m{index}": e["id"]
        for index, e in enumerate(visible, 1)
        if modern or e["kind"] == original
    }
    action = react if slot == 1 and targets else original
    feed = [
        {"ref": f"m{i}", "kind": e["kind"], "role": e["category"], "role_id": e["role_id"], "text": e["text"]}
        for i, e in enumerate(visible, 1)
    ]
    with connect(path) as conn:
        source = conn.execute(
            """SELECT c.text FROM evidence_chunks c JOIN documents d ON d.id=c.document_id
                WHERE d.project_id=? AND c.id=?""",
            (job["project_id"], actor["source"]["id"]),
        ).fetchone()
    data = {
        "role_id": actor["id"],
        "profile": {k: actor[k] for k in ("category", "identity", "focus", "stance")},
        "material": source["text"] if source else "",
        "announcement_kind": "hypothesis",
        "hypothesis": env["announcement"],
        "question": env["question"],
        "round": round_index + 1,
        "platform": platform,
        "action": action,
        "visible": feed,
        "eligible_parents": list(targets) if action == react else [],
        "own_memory": [{"event_id": e["id"], "text": e["text"]} for e in memory],
    }
    if modern:
        del data["action"]
        data["allowed_actions"] = list(PLATFORM_ACTIONS[platform]) if targets else [original]
        data["eligible_parents"] = list(targets)
        data["profile"]["graph_topic"] = actor["graph_label"]
        data["platform_recent_actions"] = {
            kind: sum(row["kind"] == kind for row in visible) for kind in PLATFORM_ACTIONS[platform]
        }
    return data, actor, targets, [e["id"] for e in visible], [e["id"] for e in memory]


def validate_action(result, data, targets):
    action = result.get("action")
    allowed = data["allowed_actions"] if "allowed_actions" in data else [data["action"]]
    if any(result.get(k) != data[k] for k in ("role_id", "platform")) or action not in allowed:
        raise ModelFailure("invalid_action", "模型返回的角色、平台或动作无效。")
    parent = result.get("parent")
    if action in ("repost", "reply", "comment"):
        if not isinstance(parent, str) or parent not in targets:
            raise ModelFailure(
                "invalid_target", "模型引用了本次运行或本平台之外的发言。"
            )
        parent = targets[parent]
    elif parent is not None:
        raise ModelFailure("invalid_target", "原创动作不能引用父帖。")
    return require_text(result, "text", 1200), parent


def commit_event(path, job, owner, data, actor, text, parent, visible, memory):
    run_id = job["run_id"]
    position = job["completed_steps"] + 1
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute(
            """SELECT r.completed_steps,j.lease_owner,j.status FROM runs r JOIN jobs j ON j.run_id=r.id WHERE r.id=?""",
            (run_id,),
        ).fetchone()
        if (
            current["lease_owner"] != owner
            or current["status"] != "running"
            or current["completed_steps"] != position - 1
        ):
            return False
        status = "completed" if position == job["total_steps"] else "running"
        conn.execute(
            """INSERT INTO events(id,run_id,ordinal,platform,round,role_id,category,kind,text,parent_id,source_id,visible_ids,memory_ids)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"{run_id}-{position:02}",
                run_id,
                position,
                data["platform"],
                data["round"],
                actor["id"],
                actor["category"],
                data["action"],
                text,
                parent,
                actor["source"]["id"],
                json.dumps(visible),
                json.dumps(memory),
            ),
        )
        conn.execute(
            "UPDATE runs SET completed_steps=?,status=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
            (position, status, run_id),
        )
        if status == "completed":
            conn.execute(
                "UPDATE jobs SET status='completed',lease_owner=NULL,lease_until=0 WHERE run_id=?",
                (run_id,),
            )
    return True


@contextmanager
def keep_lease(path, run_id, owner, seconds):
    stopped = Event()

    def renew():
        while not stopped.wait(max(0.25, seconds / 3)):
            with connect(path) as conn:
                changed = conn.execute(
                    "UPDATE jobs SET lease_until=? WHERE run_id=? AND lease_owner=? AND status='running'",
                    (time.time() + seconds, run_id, owner),
                )
                if not changed.rowcount:
                    return

    heartbeat = Thread(target=renew, name="run-lease", daemon=True)
    heartbeat.start()
    try:
        yield
    finally:
        stopped.set()
        heartbeat.join()


def work_once(path, model, owner, lease_seconds=12):
    job = claim(path, owner, lease_seconds)
    if not job:
        return False
    run_id = job["run_id"]
    request_id = uuid4().hex
    try:
        with keep_lease(path, run_id, owner, lease_seconds):
            data, actor, targets, visible, memory = decision_context(path, job)
            decide = ask_json if "allowed_actions" in data else ask
            result = decide(
                path,
                model,
                job["project_id"],
                "decision",
                CHOICE_PROMPT if "allowed_actions" in data else DECISION_PROMPT,
                data,
                request_id,
                max_tokens=550,
                run_id=run_id,
            )
            text, parent = validate_action(result, data, targets)
            data["action"] = result["action"]
            commit_event(path, job, owner, data, actor, text, parent, visible, memory)
    except (ModelFailure, QuotaExceeded) as exc:
        with connect(path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            changed = conn.execute(
                "UPDATE jobs SET status='failed',lease_owner=NULL,lease_until=0 WHERE run_id=? AND lease_owner=?",
                (run_id, owner),
            )
            if changed.rowcount:
                conn.execute(
                    "UPDATE runs SET status='failed',error=?,error_code=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                    (str(exc), exc.code, run_id),
                )
        log_event("run.failed", run_id=run_id, request_id=request_id, reason=exc.code)
    return True
