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
from .graph_summaries import add_historical_summaries, sentence_parts
from .model import ModelFailure, ask_json

router = APIRouter(prefix="/api/v1/projects/{project_id}/graph")
PROGRESS_BATCH_SIZE = 2  # one progress update per group of at most two separately extracted chunks
INSTRUCTION = """只从所给的一个材料片段中抽取可单独回查的实体及相互关系，包括机构、群体、平台、地点、具名事件、具体议题、指标或举措。
保留材料中的具体名称；不要把多个不同事件都写成“舆情事件”。按本段的实际内容尽量充分抽取，稀少材料按实返回，可为空。
重复的实体用常见全称，aliases 仅限材料明确给出的简称或同义称谓。勿编造人物、别名、关系或任何假设性公告。
每项写一句简短、完整的中文材料事实，通常 25–70 字。节点写在材料中的身份、作用或事件；边写明双方和具体关系。
每项摘要只写本段直接支持的事实。source 为本段的 s1，summary.source_ids 为 ["s1"]。
输出 {"nodes":[{"id":"n1","label":"具体名字","kind":"类型","aliases":[],"source":"s1",
"summary":{"text":"解释实体在材料中的作用。","source_ids":["s1"]}}],
"edges":[{"from":"n1","to":"n2","label":"关系名称","source":"s1",
"summary":{"text":"说明这两个实体之间的具体事实。","source_ids":["s1"]}}]}。
局部节点 id 唯一，有向边连接本段两个不同的节点。例中的示意文字应替换为材料中的实际内容。"""


def source_rows(path, project):
    with connect(path) as conn:
        return conn.execute(
            """SELECT c.id,c.document_id,c.page,c.text,d.filename
               FROM documents d JOIN evidence_chunks c ON c.document_id=d.id
               WHERE d.project_id=? ORDER BY d.created_at,d.id,c.page,c.rowid""",
            (project,),
        ).fetchall()


def name_key(name):
    return re.sub(r"[\s“”‘’《》]+", "", unicodedata.normalize("NFKC", name).casefold())


def validate_graph(data, source):
    def supported_facts(item, *, entity):
        key = require_text(item, "source", 20)
        if key != "s1":
            raise ModelFailure("invalid_source", "模型给出的来源不属于本次读取的材料片段。")
        reference = {k: source[k] for k in ("id", "document_id", "page", "filename")}
        summary = item.get("summary")
        body = require_text(summary, "text", 240)
        if summary.get("source_ids") != [key]:
            raise ModelFailure("invalid_source", "图谱摘要的依据不属于所选实体或关系。")
        facts = []
        parts = sentence_parts(body) if entity else [body]
        for text in parts:
            if not re.search(r"[\u3400-\u9fff]", text) or name_key(text.rstrip("。！？!?；;.")) == name_key(item["label"]):
                continue
            if not text.rstrip("”’」』）)").endswith(("。", "！", "？", "!", "?", "…", ".")):
                text = text.rstrip("；;") + "。"
            facts.append(text)
        if not facts:
            raise ModelFailure("invalid_output", "图谱摘要需要说明材料中的具体事实。")
        return {"source": reference, "facts": facts}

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
                **supported_facts(item, entity=True),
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
                **supported_facts(item, entity=False),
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

    def cite(merged, item):
        source = item["source"]
        merged["sources"][source["id"]] = source
        if "leading_facts" in merged:
            merged["leading_facts"].setdefault(source["id"], item["facts"][0])
        for text in item["facts"]:
            merged["facts"].setdefault(text, set()).add(source["id"])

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
                    "facts": {},
                    "leading_facts": {},
                    "aliases": {},
                },
            )
            local_ids[node["id"]] = merged["id"]
            cite(merged, node)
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
                    "facts": {},
                },
            )
            cite(merged, edge)
    for item in [*nodes.values(), *edges.values()]:
        item["sources"] = list(item["sources"].values())
        facts = item.pop("facts")
        # Give each source's lead sentence first consideration for an entity's two slots.
        leads = item.pop("leading_facts", {}).values()
        chosen = list(dict.fromkeys([*leads, *facts]))[:2]
        supporting = {key for text in chosen for key in facts[text]}
        item["summary"] = {
            "text": "".join(chosen),
            "method": "model",
            "source_ids": [ref["id"] for ref in item["sources"] if ref["id"] in supporting],
        }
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
    return add_historical_summaries(path, project, json.loads(row["content"]))


@router.get("")
def get_graph(request: Request, project_id: str):
    project_for(request, project_id, "graph.read")
    path = request.app.state.db_path
    result = stage(path, project_id, "graph")
    if result["content"]:
        add_historical_summaries(path, project_id, result["content"])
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
    batches = list(batched(sources, PROGRESS_BATCH_SIZE))

    def build(model, request_id):
        with connect(path) as conn:
            conn.execute(
                "INSERT INTO graph_progress VALUES (?,0,?)", (request_id, len(batches))
            )

        def extract(batch):
            parts = []
            for source in batch:
                # The model that describes a fact sees only the chunk to which that fact will be bound.
                payload = {"sources": {"s1": {"page": source["page"], "text": source["text"]}}}
                raw = ask_json(path, model, project_id, "graph", INSTRUCTION, payload, request_id, max_tokens=8192)
                parts.append(validate_graph(raw, source))
            with connect(path) as conn:
                conn.execute(
                    "UPDATE graph_progress SET completed=completed+1 WHERE request_id=?",
                    (request_id,),
                )
            return parts

        # map returns batches in corpus order even when provider responses race.
        with ThreadPoolExecutor(max_workers=3) as pool:
            parts = [part for batch_parts in pool.map(extract, batches) for part in batch_parts]
        graph = merge_batches(parts)
        if not graph["nodes"]:
            raise ModelFailure("insufficient_evidence", "材料中未抽取到可核验实体。")
        graph["coverage"] = {
            "documents": len({r["document_id"] for r in sources}),
            "pages": len({(r["document_id"], r["page"]) for r in sources}),
            "chunks": len(sources),
            "batches": len(batches),
            "chunk_ids": [r["id"] for r in sources],
        }
        return graph

    return generate(request, project_id, "graph", build)
