"""Build one evidence graph from bounded extractions over the complete project corpus."""

import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from itertools import batched

from fastapi import APIRouter, Request

from .access import error, project_for
from .artifacts import generate, require_text, stage
from .db import connect
from .model import ModelFailure, ask

router = APIRouter(prefix="/api/v1/projects/{project_id}/graph")
BATCH_SIZE = 2  # each evidence chunk contains at most 520 characters
INSTRUCTION = """从每个输入片段抽取可单独回查的实体及相互关系，包括机构、群体、平台、地点、具名事件、具体议题、指标或举措。
保留材料中的具体名称；不要把多个不同事件都写成“舆情事件”。有充分材料的一批通常可区分 10–20 个实体，稀少材料按实返回，可为空。
重复的实体用常见全称，aliases 仅限材料明确给出的简称或同义称谓。勿编造人物、别名、关系或任何假设性公告。
输出 {"nodes":[{"id":"n1","label":"具体名字","kind":"类型","aliases":[],"source":"s1"}],
"edges":[{"from":"n1","to":"n2","label":"关系名称","source":"s2"}]}。
每个 source 必须是直接支持该项的输入片段代号。局部节点 id 唯一，有向边连接本批两个不同的节点。"""


def source_rows(path, project):
    with connect(path) as conn:
        rows = conn.execute(
            """SELECT c.id,c.document_id,c.page,c.text,d.filename
               FROM documents d JOIN evidence_chunks c ON c.document_id=d.id
               WHERE d.project_id=? ORDER BY d.created_at,d.id,c.page,c.rowid""",
            (project,),
        ).fetchall()
    return {f"s{i}": dict(row) for i, row in enumerate(rows, 1)}


def name_key(name):
    return re.sub(r"[\s“”‘’《》]+", "", unicodedata.normalize("NFKC", name).casefold())


def validate_graph(data, sources):
    def source(item):
        key = require_text(item, "source", 20)
        if key not in sources:
            raise ModelFailure("invalid_source", "模型给出的来源不属于本批项目材料。")
        return {k: sources[key][k] for k in ("id", "document_id", "page", "filename")}

    nodes, edges = data.get("nodes"), data.get("edges")
    if (
        not isinstance(nodes, list)
        or len(nodes) > 50
        or not isinstance(edges, list)
        or len(edges) > 100
    ):
        raise ModelFailure("invalid_graph", "图谱需要有效的实体和关系。")
    result_nodes, result_edges, ids = [], [], set()
    for item in nodes:
        key = require_text(item, "id", 50)
        if key in ids:
            raise ModelFailure("invalid_graph", "同一批图谱包含重复标识。")
        ids.add(key)
        aliases = item.get("aliases", [])
        if (
            not isinstance(aliases, list)
            or len(aliases) > 12
            or any(
                not isinstance(alias, str) or not 1 <= len(alias.strip()) <= 60
                for alias in aliases
            )
        ):
            raise ModelFailure("invalid_graph", "实体别名结构无效。")
        result_nodes.append(
            {
                "id": key,
                "label": require_text(item, "label", 60),
                "kind": require_text(item, "kind", 60),
                "aliases": aliases,
                "source": source(item),
            }
        )
    for item in edges:
        a, b = require_text(item, "from", 50), require_text(item, "to", 50)
        if a not in ids or b not in ids or a == b:
            raise ModelFailure("invalid_graph", "图谱关系的端点无效。")
        result_edges.append(
            {
                "from": a,
                "to": b,
                "label": require_text(item, "label", 90),
                "source": source(item),
            }
        )
    return result_nodes, result_edges


def merge_batches(parts):
    # A later batch may supply the common alias for two earlier mentions.
    parents = {}

    def canonical(label):
        while parents[label] != label:
            parents[label] = parents[parents[label]]
            label = parents[label]
        return label

    for batch_nodes, _ in parts:
        for node in batch_nodes:
            names = [
                name_key(x) for x in [node["label"], *node["aliases"]] if name_key(x)
            ]
            if not name_key(node["label"]):
                raise ModelFailure("invalid_graph", "实体缺少有效名称。")
            for name in names:
                parents.setdefault(name, name)
            primary = canonical(names[0])
            for alias in names[1:]:
                parents[canonical(alias)] = primary

    def cite(item, source):
        if source["id"] not in item["sources"]:
            item["sources"][source["id"]] = source

    nodes, edges = {}, {}
    for batch_nodes, batch_edges in parts:
        local_ids = {}
        for node in batch_nodes:
            key = canonical(name_key(node["label"]))
            merged = nodes.setdefault(
                key,
                {
                    "id": f"n{len(nodes) + 1}",
                    "label": node["label"],
                    "kind": node["kind"],
                    "source": node["source"],
                    "sources": {},
                    "aliases": {},
                },
            )
            local_ids[node["id"]] = merged["id"]
            cite(merged, node["source"])
            for alias in [node["label"], *node["aliases"]]:
                if alias != merged["label"]:
                    merged["aliases"][alias] = None
        for edge in batch_edges:
            a, b = local_ids[edge["from"]], local_ids[edge["to"]]
            if a == b:
                continue
            key = (a, b, name_key(edge["label"]))
            merged = edges.setdefault(
                key,
                {
                    "id": f"e{len(edges) + 1}",
                    "from": a,
                    "to": b,
                    "label": edge["label"],
                    "source": edge["source"],
                    "sources": {},
                },
            )
            cite(merged, edge["source"])
    for item in [*nodes.values(), *edges.values()]:
        item["sources"] = list(item["sources"].values())
    for node in nodes.values():
        node["aliases"] = list(node["aliases"])
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def graph_version(path, project, version):
    with connect(path) as conn:
        row = conn.execute(
            "SELECT content FROM artifacts WHERE project_id=? AND id=? AND kind='graph' AND status='complete'",
            (project, version),
        ).fetchone()
    if not row:
        raise error(404, "graph_not_found", "找不到该项目的图谱版本。")
    return json.loads(row["content"])


@router.get("")
def get_graph(request: Request, project_id: str):
    project_for(request, project_id, "graph.read")
    path = request.app.state.db_path
    result = stage(path, project_id, "graph")
    with connect(path) as conn:
        row = conn.execute(
            "SELECT completed,total FROM graph_progress WHERE request_id=?",
            ((result["attempt"] or {}).get("request_id"),),
        ).fetchone()
    result["progress"] = dict(row) if row else None
    return result


@router.get("/{version}")
def read_version(request: Request, project_id: str, version: str):
    project_for(request, project_id, "graph.read")
    return graph_version(request.app.state.db_path, project_id, version)


@router.post("")
def build_graph(request: Request, project_id: str):
    project_for(request, project_id, "graph.build", write=True)
    path = request.app.state.db_path
    sources = source_rows(path, project_id)
    if not sources:
        raise error(409, "missing_evidence", "请先导入可检索的背景材料。")
    batches = [dict(batch) for batch in batched(sources.items(), BATCH_SIZE)]

    def build(model, request_id):
        with connect(path) as conn:
            conn.execute(
                "INSERT INTO graph_progress VALUES (?,0,?)", (request_id, len(batches))
            )

        def extract(batch):
            rows = {k: {"page": v["page"], "text": v["text"]} for k, v in batch.items()}
            prompt = INSTRUCTION
            for attempt in range(3):
                try:
                    raw = ask(
                        path,
                        model,
                        project_id,
                        "graph",
                        prompt,
                        {"sources": rows},
                        request_id,
                        max_tokens=5000,
                    )
                    break
                except ModelFailure as failure:
                    if attempt == 2 or failure.code not in {
                        "model_invalid_json",
                        "model_output_limit",
                    }:
                        raise
                    prompt = (
                        INSTRUCTION
                        + " 上次结果无法解析。请缩短标签及关系描述，严格闭合 JSON，避免引号嵌套。"
                    )
            part = validate_graph(raw, batch)
            with connect(path) as conn:
                conn.execute(
                    "UPDATE graph_progress SET completed=completed+1 WHERE request_id=?",
                    (request_id,),
                )
            return part

        # map returns batches in corpus order even when provider responses race.
        with ThreadPoolExecutor(max_workers=3) as pool:
            parts = list(pool.map(extract, batches))
        graph = merge_batches(parts)
        if not graph["nodes"]:
            raise ModelFailure("insufficient_evidence", "材料中未抽取到可核验实体。")
        graph["coverage"] = {
            "documents": len({r["document_id"] for r in sources.values()}),
            "pages": len({(r["document_id"], r["page"]) for r in sources.values()}),
            "chunks": len(sources),
            "batches": len(batches),
            "chunk_ids": [r["id"] for r in sources.values()],
        }
        return graph

    return generate(request, project_id, "graph", build)
