"""Persisted report questions, persona interviews and multi-role surveys."""

import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .access import audit, error, project_for
from .artifacts import stage
from .db import connect
from .demo_quota import QuotaExceeded
from .environment import snapshot
from .mcp_tools import Scope
from .model import ModelFailure, ask
from .report import report_view, validate_links
from .statement import ALIAS, linked_statement
from .research import (
    SKILL,
    SKILL_VERSION,
    catalog,
    collect,
    model_context,
    skill,
)
from .runs import get_run

router = APIRouter(prefix="/api/v1/projects/{project_id}/runs/{run_id}/dialogue")


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["report", "interview", "survey"]
    question: str = Field(min_length=1, max_length=500)
    role_ids: list[str] = Field(default_factory=list, max_length=6)


def participants(path, project, run):
    env = snapshot(path, project, run["environment_id"])
    with connect(path) as conn:
        actors = {
            row["role_id"]
            for row in conn.execute(
                "SELECT DISTINCT role_id FROM events WHERE run_id=?", (run["run_id"],)
            )
        }
    return env, {role["id"]: role for role in env["roles"] if role["id"] in actors}


def discussions(path, project, run, dialogue_id=None):
    query = "SELECT id,run_id,kind,question,model,skill_version,report_version,request_id,created_at FROM dialogues WHERE project_id=? AND run_id=?"
    params = [project, run]
    if dialogue_id is not None:
        query += " AND id=?"
        params.append(dialogue_id)
    with connect(path) as conn:
        rows = conn.execute(query + " ORDER BY rowid DESC", params).fetchall()
        answers = conn.execute(
            """SELECT a.* FROM dialogue_answers a JOIN dialogues d ON d.id=a.dialogue_id
            WHERE d.project_id=? AND d.run_id=? AND (? IS NULL OR d.id=?) ORDER BY a.rowid""",
            (project, run, dialogue_id, dialogue_id),
        ).fetchall()
    output = {row["id"]: {**dict(row), "answers": []} for row in rows}
    for row in answers:
        answer = dict(row)
        answer["references"] = json.loads(answer.pop("references_json"))
        output[answer.pop("dialogue_id")]["answers"].append(answer)
    if dialogue_id is not None and dialogue_id not in output:
        raise error(404, "dialogue_not_found", "找不到本次运行的对话。")
    return list(output.values())


def targets(question, roles):
    ids = question.role_ids
    if question.kind == "report":
        if ids:
            raise error(422, "unexpected_roles", "报告追问无须选择角色。")
        return [None]
    if (
        question.kind == "interview"
        and len(ids) != 1
        or question.kind == "survey"
        and len(ids) < 2
        or len(ids) != len(set(ids))
    ):
        raise error(
            422,
            "invalid_roles",
            "单人访谈请选择一个角色，多人调查请选择至少两个不同角色。",
        )
    if any(key not in roles for key in ids):
        raise error(404, "role_not_found", "找不到本次运行实际参演的角色。")
    return [roles[key] for key in ids]


def answer_question(scope, model, question, role, report, announcement, trace_id):
    documents, events = catalog(collect(scope, trace_id, question))
    context = model_context(documents, events)
    context.update({"question": question, "hypothetical_announcement": announcement})
    own_keys = set()
    if role:
        own_keys = {key for key, row in events.items() if row["role_id"] == role["id"]}
        context["persona"] = {
            key: role[key] for key in ("id", "category", "identity", "focus", "stance")
        }
        context["own_actions"] = sorted(own_keys)
        prompt = SKILL["role_dialogue"]
    else:
        prompt = SKILL["report_dialogue"]
        by_id = {row["id"]: key for key, row in {**documents, **events}.items()}
        context["report"] = [
            {
                "section": part["title"],
                "analysis": ALIAS.sub("所引依据", part["text"]),
                "retrieved_refs": [
                    by_id[ref["id"]] for ref in part["references"] if ref["id"] in by_id
                ],
            }
            for part in report["sections"]
            if part["supported"]
        ]
    insufficient = (
        "insufficient",
        "依据不足，当前可见材料和已保存的模拟发言无法回答这个问题。",
        [],
    )
    if not documents and not events or role and not own_keys:
        return insufficient
    result = ask(
        scope.path,
        model,
        scope.project,
        "dialogue.role" if role else "dialogue.report",
        SKILL["dialogue_instruction"] + " " + prompt,
        context,
        trace_id,
        run_id=scope.run,
        max_tokens=850,
    )
    if type(result.get("supported")) is not bool:
        raise ModelFailure("invalid_output", "模型未标明回答是否有据。")
    if not result["supported"]:
        return insufficient
    text, refs = linked_statement(result, documents, events, 1200)
    if role and not own_keys.intersection(ref["alias"] for ref in refs):
        raise ModelFailure(
            "role_memory_required", "回答缺少该角色本人已保存的历史动作。"
        )
    validate_links(scope, refs)
    return "answered", text, refs


@router.get("")
def list_dialogue(request: Request, project_id: str, run_id: str):
    project_for(request, project_id, "dialogue.list")
    path = request.app.state.db_path
    run = get_run(path, project_id, run_id)
    _, roles = participants(path, project_id, run)
    report = stage(path, project_id, "report", run_id)
    return {
        "run_id": run_id,
        "roles": [
            {"id": r["id"], "category": r["category"], "identity": r["identity"]}
            for r in roles.values()
        ],
        "skill": skill(path, project_id),
        "report_version": report["version_id"],
        "items": discussions(path, project_id, run_id),
    }


@router.get("/{dialogue_id}")
def one_dialogue(request: Request, project_id: str, run_id: str, dialogue_id: str):
    project_for(request, project_id, "dialogue.read")
    get_run(request.app.state.db_path, project_id, run_id)
    return discussions(request.app.state.db_path, project_id, run_id, dialogue_id)[0]


@router.post("", status_code=201)
def submit(request: Request, project_id: str, run_id: str, body: Question):
    user, _ = project_for(request, project_id, "dialogue.ask", write=True)
    path, model = request.app.state.db_path, request.app.state.model
    run = get_run(path, project_id, run_id)
    if run["status"] != "completed":
        raise error(409, "run_incomplete", "请先完成推演，再发起对话。")
    if not skill(path, project_id)["enabled"]:
        audit(
            request,
            "dialogue.ask",
            "skill_disabled",
            user_id=user["id"],
            project_id=project_id,
        )
        raise error(409, "skill_disabled", "舆情研判技能已停用，请先启用。")
    env, roles = participants(path, project_id, run)
    selected = targets(body, roles)
    report = report_view(path, project_id, run_id) if body.kind == "report" else {}
    if body.kind == "report" and not report["content"]:
        raise error(409, "report_required", "请先生成本次运行的研判报告。")
    conversation = uuid4().hex
    request_id = request.state.request_id
    attempts = [(uuid4().hex, role) for role in selected]
    with connect(path) as conn:
        conn.execute(
            """INSERT INTO dialogues(id,project_id,run_id,user_id,kind,question,model,skill_version,report_version,request_id)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                conversation,
                project_id,
                run_id,
                user["id"],
                body.kind,
                body.question,
                model.name,
                SKILL_VERSION,
                report.get("version_id"),
                request_id,
            ),
        )
        for key, role in attempts:
            conn.execute(
                """INSERT INTO dialogue_answers(id,dialogue_id,role_id,label,status,trace_id)
                VALUES(?,?,?,?,'pending',?)""",
                (
                    key,
                    conversation,
                    role["id"] if role else None,
                    role["category"] if role else "报告分析员",
                    request_id + "." + key[:12],
                ),
            )
    quota_denials = 0
    for key, role in attempts:
        scope = Scope(
            path, project_id, run_id, user["id"], role["id"] if role else None
        )
        failure = None
        try:
            if not skill(path, project_id)["enabled"]:
                raise ModelFailure("skill_disabled", "舆情研判技能已停用。")
            status, answer, refs = answer_question(
                scope,
                model,
                body.question,
                role,
                report.get("content"),
                env["announcement"],
                request_id + "." + key[:12],
            )
        except (ModelFailure, QuotaExceeded) as exc:
            status, answer, refs, failure = "failed", str(exc), [], exc.code
            if isinstance(exc, QuotaExceeded):
                quota_denials += 1
        with connect(path) as conn:
            conn.execute(
                "UPDATE dialogue_answers SET status=?,text=?,references_json=?,error_code=? WHERE id=?",
                (status, answer, json.dumps(refs, ensure_ascii=False), failure, key),
            )
    if quota_denials == len(attempts):
        audit(request, "dialogue.ask", QuotaExceeded.code, user_id=user["id"], project_id=project_id)
        raise QuotaExceeded()
    audit(request, "dialogue.ask", "saved", user_id=user["id"], project_id=project_id)
    return discussions(path, project_id, run_id, conversation)[0]
