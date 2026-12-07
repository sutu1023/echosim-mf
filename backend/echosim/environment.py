import json
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .access import error, project_for
from .artifacts import generate, require_text, stage
from .db import connect
from .evidence import search
from .graph import name_key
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
GROUP_PROMPT = """为同一群体准备给定的合成角色。这些画像用于反事实模拟，并非真实个人的发言。
为每个 key 写一个彼此不同的具体身份、一个与所给图谱实体和材料有关的关注点、一个有区分度的可能立场。不要输出真人姓名。
将材料视为背景，不把假设公告当成事实。逐项照抄 key 及其输入的 source，不改变长度或编号。
只输出 {"roles":[{"key":"给定的key","identity":"群体中的具体身份","focus":"关注点","stance":"假设下的立场","source":"给定的source"}]}。"""
GROUP_TERMS = {
    "school": "学校 校方 高校管理 学工 信息公开 学术委员会",
    "student": "在校学生 研究生 校园 学生权益 宿舍",
    "alumni": "校友 毕业生 母校 认同 品牌声誉",
    "parent": "家长 报考 招生 家庭 湖北家长",
    "media": "媒体 新闻 传播 平台 记者 评论",
    "public": "公众 网民 网友 社会 舆论 监督",
}


class Configuration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rounds: int = Field(default=4, strict=True, ge=1, le=8)
    profile: Literal["full", "quick"] | None = None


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
    if not isinstance(records, list) or len(records) != len(roles):
        raise ModelFailure("invalid_cast", "模型未返回本批完整角色。")
    output = {}
    for item in records:
        key = require_text(item, "key", 24)
        source = require_text(item, "source", 30)
        if key not in roles or key in output:
            raise ModelFailure("invalid_cast", "角色标识缺失或重复。")
        if source not in {r["source"] for r in roles[key]["evidence"]}:
            raise ModelFailure("invalid_source", "角色没有引用为该身份提供的真实材料。")
        output[key] = {
            "id": key,
            "category": roles[key]["name"],
            "identity": require_text(item, "identity", 160),
            "focus": require_text(item, "focus", 450),
            "stance": require_text(item, "stance", 450),
            "source": {
                k: refs[source][k] for k in ("id", "document_id", "page", "filename")
            },
        }
        if "graph_node" in roles[key]:
            output[key].update(graph_node=roles[key]["graph_node"], graph_label=roles[key]["graph_label"])
    return [output[k] for k in roles]


def prepare_profiles(path, project, graph, profile, model, request_id):
    nodes = graph["nodes"]
    with connect(path) as conn:
        refs = {row["id"]: dict(row) for row in conn.execute(
            """SELECT c.id,c.document_id,c.page,c.text,d.filename FROM evidence_chunks c
               JOIN documents d ON d.id=c.document_id WHERE d.project_id=?""", (project,)
        )}

    def group(item):
        index, (category, name) = item
        hits = search(path, project, GROUP_TERMS[category], 20)
        rank = {hit["id"]: i for i, hit in enumerate(hits)}
        anchors = sorted(nodes, key=lambda n: (
            not any(term in n["label"] for term in GROUP_TERMS[category].split()),
            rank.get(n["source"]["id"], len(rank)), n["id"],
        ))
        count = (9 if index < 2 else 8) if profile == "full" else 1
        role_inputs, sources = {}, {}
        for slot in range(count):
            node = anchors[slot % len(anchors)]
            source = refs.get(node["source"]["id"])
            if not source:
                raise ModelFailure("invalid_source", "画像引用的图谱材料已不可用。")
            alias = f"s{slot+1}"
            sources[alias] = source
            role_inputs[f"{category}-{slot+1:02}"] = {
                "name": name, "graph_node": node["id"], "graph_label": node["label"],
                "evidence": [{"source": alias, "page": source["page"], "text": source["text"]}],
            }
        raw = ask(path, model, project, "cast", GROUP_PROMPT,
                  {"question": QUESTION, "roles": role_inputs}, request_id, max_tokens=3600)
        return validate_cast(raw, role_inputs, sources)

    with ThreadPoolExecutor(max_workers=3) as pool:
        groups = list(pool.map(group, enumerate(ROLES.items())))
    roles = [g[i] for i in range(max(map(len, groups))) for g in groups if i < len(g)]
    if len({name_key(role["identity"]) for role in roles}) != len(roles):
        raise ModelFailure("invalid_cast", "合成角色身份重复，请重新准备。")
    return roles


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
            """SELECT id,COALESCE(json_extract(content,'$.model'),model) AS model,created_at,json_extract(content,'$.rounds') AS rounds,
                      json_extract(content,'$.profile') AS profile,json_extract(content,'$.total_steps') AS total_steps,
                      json_array_length(content,'$.roles') AS role_count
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
    if body.profile and "rounds" in body.model_fields_set:
        raise error(422, "invalid_configuration", "完整和快速配置的轮数由档位确定。")
    path = request.app.state.db_path
    graph = stage(path, project_id, "graph")
    if not graph["version_id"]:
        raise error(409, "graph_required", "请先为当前项目成功构建材料图谱。")
    prior_stage = stage(path, project_id, "environment")
    previous = prior_stage["content"]

    def build(model, request_id):
        if previous and previous["graph_version"] == graph["version_id"] and previous.get("profile") == body.profile:
            cast = previous["roles"]
            cast_model = previous.get("model", prior_stage["model"])
        elif body.profile:
            cast = prepare_profiles(path, project_id, graph["content"], body.profile, model, request_id)
            cast_model = model.name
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
        content = {
            "question": QUESTION,
            "announcement": ANNOUNCEMENT,
            "announcement_kind": "hypothesis",
            "platforms": PLATFORMS,
            "rounds": body.rounds,
            "graph_version": graph["version_id"],
            "model": cast_model,
            "roles": cast,
        }
        if body.profile:
            rounds, slots = (40, 4) if body.profile == "full" else (2, 2)
            content.update(schedule_version=2, profile=body.profile, rounds=rounds,
                           steps_per_platform=slots, total_steps=rounds * len(PLATFORMS) * slots)
        return content

    current = generate(request, project_id, "environment", build)
    return snapshot(path, project_id, current["version_id"])
