import json
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .access import error, project_for
from .artifacts import generate, require_text, stage
from .db import connect
from .evidence import search
from .model import ModelFailure, ask

router = APIRouter(prefix="/api/v1/projects/{project_id}/environments")
QUESTION = "如果武汉大学发布了对肖某某处分的撤销公告，大众舆情走向会怎么样"
ANNOUNCEMENT = "假设武汉大学发布公告，撤销此前对肖某某的处分。"
PLATFORMS = ["shortpost", "forum"]
ROLES = {
    "school": "校方",
    "student": "学生",
    "alumni": "校友",
    "parent": "家长",
    "media": "媒体",
    "public": "公众",
}
CAST_PROMPT = """准备六个合成的群体代理，并非真实人物的引述。每个类别恰好出现一次，使用给定的精确角色 key，依据其 evidence 中的一个 source。
为角色起一个群体身份，写其关注点和在假设公告发布时的可能立场。不要添加材料以外的具体事实。不要输出真实个人姓名。
输出 {"roles":[{"key":"school","identity":"身份","focus":"关注点","stance":"可能立场","source":"s1"}]}。"""


class Configuration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rounds: int = Field(default=4, strict=True, ge=1, le=8)


def inputs(path, project):
    roles, refs = {}, {}
    for key, name in ROLES.items():
        hits = search(path, project, name, 3)
        if not hits:
            hits = search(path, project, "大学 治理 处分 舆情 关注", 2)
        if not hits:
            raise error(409, "missing_evidence", "当前项目没有可供角色引用的材料。")
        rows = []
        for hit in hits:
            alias = "s" + str(len(refs) + 1)
            refs[alias] = hit
            rows.append(
                {"source": alias, "page": hit["page"], "text": hit["text"][:420]}
            )
        roles[key] = {"name": name, "evidence": rows}
    return roles, refs


def validate_cast(result, roles, refs):
    records = result.get("roles")
    if not isinstance(records, list) or len(records) != len(ROLES):
        raise ModelFailure("invalid_cast", "模型未返回完整的六类角色。")
    output = {}
    for item in records:
        key = require_text(item, "key", 24)
        source = require_text(item, "source", 30)
        if key not in ROLES or key in output:
            raise ModelFailure("invalid_cast", "角色类别缺失或重复。")
        if source not in {r["source"] for r in roles[key]["evidence"]}:
            raise ModelFailure("invalid_source", "角色没有引用为该身份提供的真实材料。")
        output[key] = {
            "id": key,
            "category": ROLES[key],
            "identity": require_text(item, "identity", 160),
            "focus": require_text(item, "focus", 450),
            "stance": require_text(item, "stance", 450),
            "source": {
                k: refs[source][k] for k in ("id", "document_id", "page", "filename")
            },
        }
    return [output[k] for k in ROLES]


def snapshot(path, project, version):
    with connect(path) as conn:
        row = conn.execute(
            """SELECT id,model,created_at,content FROM artifacts
                WHERE id=? AND project_id=? AND kind='environment' AND status='complete'""",
            (version, project),
        ).fetchone()
    if not row:
        raise error(404, "environment_not_found", "找不到该项目的环境快照。")
    return {
        "id": row["id"],
        "model": row["model"],
        "created_at": row["created_at"],
        **json.loads(row["content"]),
    }


@router.get("")
def list_environments(request: Request, project_id: str):
    project_for(request, project_id, "environment.list")
    with connect(request.app.state.db_path) as conn:
        rows = conn.execute(
            """SELECT id,COALESCE(json_extract(content,'$.model'),model) AS model,created_at,json_extract(content,'$.rounds') AS rounds
               FROM artifacts WHERE project_id=? AND kind='environment' AND status='complete' ORDER BY rowid DESC""",
            (project_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{version}")
def get_environment(request: Request, project_id: str, version: str):
    project_for(request, project_id, "environment.read")
    return snapshot(request.app.state.db_path, project_id, version)


@router.post("", status_code=201)
def prepare(request: Request, project_id: str, body: Configuration):
    project_for(request, project_id, "environment.prepare", write=True)
    path = request.app.state.db_path
    graph = stage(path, project_id, "graph")
    if not graph["version_id"]:
        raise error(409, "graph_required", "请先为当前项目成功构建材料图谱。")
    prior_stage = stage(path, project_id, "environment")
    previous = prior_stage["content"]

    def build(model, request_id):
        if previous and previous["graph_version"] == graph["version_id"]:
            cast = previous["roles"]
            cast_model = previous.get("model", prior_stage["model"])
        else:
            role_inputs, refs = inputs(path, project_id)
            raw = ask(
                path,
                model,
                project_id,
                "cast",
                CAST_PROMPT,
                {
                    "question": QUESTION,
                    "graph": [n["label"] for n in graph["content"]["nodes"]],
                    "roles": role_inputs,
                },
                request_id,
            )
            cast = validate_cast(raw, role_inputs, refs)
            cast_model = model.name
        return {
            "question": QUESTION,
            "announcement": ANNOUNCEMENT,
            "announcement_kind": "hypothesis",
            "platforms": PLATFORMS,
            "rounds": body.rounds,
            "graph_version": graph["version_id"],
            "model": cast_model,
            "roles": cast,
        }

    current = generate(request, project_id, "environment", build)
    return snapshot(path, project_id, current["version_id"])
