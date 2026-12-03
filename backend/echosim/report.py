from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from .access import audit, error, project_for
from .artifacts import generate, require_text, stage
from .db import connect
from .environment import snapshot
from .mcp_tools import Scope
from .model import ModelFailure, ask
from .research import (
    SKILL,
    SKILL_ID,
    SKILL_NAME,
    SKILL_VERSION,
    catalog,
    citations,
    collect,
    model_context,
    skill,
    trace,
)
from .runs import get_run

router = APIRouter(prefix="/api/v1/projects/{project_id}")
SECTIONS = [(item["id"], item["title"]) for item in SKILL["sections"]]


class SkillChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def progress(path, request_id, phase, completed):
    with connect(path) as conn:
        conn.execute(
            """INSERT INTO report_progress(request_id,phase,completed) VALUES (?,?,?)
            ON CONFLICT(request_id) DO UPDATE SET phase=excluded.phase,completed=excluded.completed""",
            (request_id, phase, completed),
        )


def report_view(path, project, run):
    result = stage(path, project, "report", run)
    attempt = result["attempt"]
    result.update(
        {"run_id": run, "progress": None, "trace": [], "skill": skill(path, project)}
    )
    if attempt:
        with connect(path) as conn:
            row = conn.execute(
                "SELECT phase,completed FROM report_progress WHERE request_id=?",
                (attempt["request_id"],),
            ).fetchone()
        if row:
            result["progress"] = {**dict(row), "total": len(SECTIONS)}
        result["trace"] = trace(path, project, run, attempt["request_id"])
    return result


def validate_links(scope, references):
    if not scope.authorized():
        raise ModelFailure("scope_denied", "运行或项目权限已发生变化，请重新打开项目。")
    with connect(scope.path) as conn:
        for ref in references:
            if ref["kind"] == "material":
                row = conn.execute(
                    """SELECT 1 FROM evidence_chunks c JOIN documents d ON d.id=c.document_id
                    WHERE c.id=? AND c.document_id=? AND c.page=? AND d.project_id=?""",
                    (ref["id"], ref["document_id"], ref["page"], scope.project),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT 1 FROM events e JOIN runs r ON r.id=e.run_id
                    WHERE e.id=? AND r.id=? AND r.project_id=?""",
                    (ref["id"], scope.run, scope.project),
                ).fetchone()
            if row is None:
                raise ModelFailure("invalid_reference", "引用已不可用，请重新取证。")


def build_report(scope, environment, model, request_id):
    progress(scope.path, request_id, "正在通过 MCP 读取材料和模拟事件", 0)
    question = environment["question"]
    data = collect(scope, request_id, (question + " " + SKILL["retrieval_terms"])[:500])
    documents, events = catalog(data)
    context = model_context(documents, events)
    sections = []
    for number, (key, title) in enumerate(SECTIONS):
        progress(scope.path, request_id, "正在分析" + title, number)
        section = {
            "id": key,
            "title": title,
            "supported": False,
            "text": "依据不足，当前材料和模拟发言无法支持这一结论。",
            "references": [],
        }
        if documents and events:
            output = ask(
                scope.path,
                model,
                scope.project,
                "report." + key,
                SKILL["report_instruction"],
                {
                    **context,
                    "question": question,
                    "hypothetical_announcement": environment["announcement"],
                    "section": title,
                },
                request_id,
                run_id=scope.run,
                max_tokens=750,
            )
            if type(output.get("supported")) is not bool:
                raise ModelFailure("invalid_output", "模型未说明分析是否有据。")
            if output["supported"]:
                refs = citations(output.get("refs"), documents, events)
                if {ref["kind"] for ref in refs} != set(
                    SKILL["required_report_citations"]
                ):
                    raise ModelFailure(
                        "invalid_reference", "章节缺少材料或模拟发言的依据。"
                    )
                section.update(
                    text=require_text(output, "text", 1000),
                    references=refs,
                    supported=True,
                )
        sections.append(section)
    if not skill(scope.path, scope.project)["enabled"]:
        raise ModelFailure("skill_disabled", "舆情研判技能已停用。")
    validate_links(
        scope, [ref for section in sections for ref in section["references"]]
    )
    progress(scope.path, request_id, "生成完成", len(sections))
    return {
        "run_id": scope.run,
        "title": "舆情研判报告",
        "question": question,
        "sections": sections,
        "skill": {"id": SKILL_ID, "name": SKILL_NAME, "version": SKILL_VERSION},
        "model": model.name,
        "request_id": request_id,
    }


@router.get("/skills/opinion-assessment")
def read_skill(request: Request, project_id: str):
    project_for(request, project_id, "skill.read")
    return skill(request.app.state.db_path, project_id)


@router.patch("/skills/opinion-assessment")
def set_skill(request: Request, project_id: str, body: SkillChange):
    user, _ = project_for(request, project_id, "skill.update", write=True)
    path = request.app.state.db_path
    with connect(path) as conn:
        conn.execute(
            """INSERT INTO project_skills(project_id,skill_id,enabled) VALUES (?,?,?) ON CONFLICT(project_id,skill_id)
            DO UPDATE SET enabled=excluded.enabled""",
            (project_id, SKILL_ID, body.enabled),
        )
    audit(
        request,
        "skill.update",
        "enabled" if body.enabled else "disabled",
        user_id=user["id"],
        project_id=project_id,
    )
    return skill(path, project_id)


@router.get("/runs/{run_id}/report")
def read_report(request: Request, project_id: str, run_id: str):
    project_for(request, project_id, "report.read")
    path = request.app.state.db_path
    get_run(path, project_id, run_id)
    return report_view(path, project_id, run_id)


@router.post("/runs/{run_id}/report")
def create_report(request: Request, project_id: str, run_id: str):
    user, _ = project_for(request, project_id, "report.generate", write=True)
    path = request.app.state.db_path
    run = get_run(path, project_id, run_id)
    if run["status"] != "completed":
        raise error(409, "run_incomplete", "请先完成本次模拟。")
    if not skill(path, project_id)["enabled"]:
        audit(
            request,
            "report.generate",
            "skill_disabled",
            user_id=user["id"],
            project_id=project_id,
        )
        raise error(409, "skill_disabled", "舆情研判技能已停用，请先启用。")
    env = snapshot(path, project_id, run["environment_id"])
    scope = Scope(path, project_id, run_id, user["id"])

    def build(model, request_id):
        return build_report(scope, env, model, request_id)

    generate(request, project_id, "report", build, run_id)
    audit(
        request,
        "report.generate",
        "complete",
        user_id=user["id"],
        project_id=project_id,
    )
    return report_view(path, project_id, run_id)
