from fastapi import APIRouter, Request

from .access import error, project_for
from .artifacts import generate, require_text, stage
from .db import connect
from .evidence import search
from .model import ModelFailure, ask

router = APIRouter(prefix="/api/v1/projects/{project_id}/graph")
INSTRUCTION = """从这些背景材料提取 6–9 个实体或议题，和 5–10 条有出处的有向关系。同一项目引文是唯一依据，避免将假设公告视为发生的事实。
输出 {"nodes":[{"id":"n1","label":"名字","kind":"机构/群体/事件/议题","source":"s1"}],
"edges":[{"from":"n1","to":"n2","label":"简短关系名称","source":"s2"}]}。
节点标识唯一，每条边须连接两个不同的已列节点，source 必须完全等于输入的一条引用代号。"""


def source_rows(path, project):
    hits = search(
        path,
        project,
        "武汉大学 肖某某 处分 时间线 校方 家长 学生 媒体 校友 治理 程序",
        12,
    )
    with connect(path) as conn:
        extra = conn.execute(
            """SELECT c.id,c.document_id,c.page,c.text,d.filename FROM evidence_chunks c JOIN
                documents d ON d.id=c.document_id WHERE d.project_id=? ORDER BY d.created_at,c.page,c.rowid LIMIT 12""",
            (project,),
        ).fetchall()
    unique = {hit["id"]: hit for hit in hits}
    for row in extra:
        unique.setdefault(row["id"], dict(row))
    return {f"s{i}": r for i, r in enumerate(list(unique.values())[:16], 1)}


def validate_graph(data, sources):
    def source(item):
        key = require_text(item, "source", 20)
        if key not in sources:
            raise ModelFailure("invalid_source", "模型给出的来源不属于本次项目材料。")
        return {k: sources[key][k] for k in ("id", "document_id", "page", "filename")}

    nodes, edges = data.get("nodes"), data.get("edges")
    if (
        not isinstance(nodes, list)
        or not 2 <= len(nodes) <= 30
        or not isinstance(edges, list)
        or not 1 <= len(edges) <= 60
    ):
        raise ModelFailure("invalid_graph", "图谱需要有效的实体和关系。")
    result_nodes, result_edges, ids = [], [], set()
    for n in nodes:
        key = require_text(n, "id", 50)
        if key in ids:
            raise ModelFailure("invalid_graph", "图谱包含重复的节点。")
        ids.add(key)
        result_nodes.append(
            {
                "id": key,
                "label": require_text(n, "label", 60),
                "kind": require_text(n, "kind", 60),
                "source": source(n),
            }
        )
    for index, e in enumerate(edges):
        a, b = require_text(e, "from", 50), require_text(e, "to", 50)
        if a not in ids or b not in ids or a == b:
            raise ModelFailure("invalid_graph", "图谱关系的端点无效。")
        result_edges.append(
            {
                "id": f"e{index + 1}",
                "from": a,
                "to": b,
                "label": require_text(e, "label", 90),
                "source": source(e),
            }
        )
    return {"nodes": result_nodes, "edges": result_edges}


@router.get("")
def get_graph(request: Request, project_id: str):
    project_for(request, project_id, "graph.read")
    return stage(request.app.state.db_path, project_id, "graph")


@router.post("")
def build_graph(request: Request, project_id: str):
    project_for(request, project_id, "graph.build", write=True)
    path = request.app.state.db_path
    sources = source_rows(path, project_id)
    if not sources:
        raise error(409, "missing_evidence", "请先导入可检索的背景材料。")

    def build(model, request_id):
        rows = {k: {"page": v["page"], "text": v["text"]} for k, v in sources.items()}
        result = ask(
            path, model, project_id, "graph", INSTRUCTION, {"sources": rows}, request_id
        )
        return validate_graph(result, sources)

    return generate(request, project_id, "graph", build)
