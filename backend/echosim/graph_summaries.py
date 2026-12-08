"""Sentence boundaries and source-scoped excerpts for graph summaries."""

import re
import unicodedata
from itertools import batched

from .db import connect

SENTENCE_END = re.compile(r'(?:[。！？!?；;]+|…{2,}|\.(?=[\s\u3400-\u9fff”’」』]|$))(?:[”’」』）)]+[。！？!?]*)*|\n+')


def matching_text(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).casefold())


def sentence_parts(text):
    parts = []
    start = 0
    for mark in SENTENCE_END.finditer(text):
        parts.append(text[start:mark.end()].strip())
        start = mark.end()
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def sentences(text):
    # PDF extraction often wraps Chinese words or inserts spaces within them.
    lines = [
        line.strip() for line in text.splitlines()
        if not re.match(r"^\s*(?:file://|\d{4}/\d+/\d+\s|\d+\.\d+\s)", line)
    ]
    body = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", " ".join(lines))
    return sentence_parts(body)


def quoted_summary(refs, passages, groups):
    # Prefer one matching sentence. Some relations name one endpoint several sentences earlier.
    widths = (1, 2) if len(groups) == 1 else (1, 2, 3)
    for width in widths:
        best = None
        best_score = None
        for ref in refs:
            parts = passages.get(ref["id"], ())
            for start in range(len(parts) - width + 1):
                quote = "".join(parts[start:start + width])
                if not 8 <= len(quote) <= 240:
                    continue
                key = matching_text(quote)
                if not all(any(name in key for name in names) for names in groups):
                    continue
                score = (sum(names[0] in key for names in groups), key.startswith(groups[0][0]))
                if best_score is None or score > best_score:
                    best_score = score
                    best = {"text": quote, "method": "extractive", "source_ids": [ref["id"]]}
        if best:
            return best
    return None


def add_historical_summaries(path, project, graph):
    missing = [item for group in ("nodes", "edges") for item in graph[group] if item.get("summary") is None]
    if not missing:
        return graph

    def references(item):
        return item.get("sources") or [item["source"]]

    ids = dict.fromkeys(ref["id"] for item in missing for ref in references(item))
    passages = {}
    with connect(path) as conn:
        for batch in batched(ids, 500):
            marks = ",".join("?" for _ in batch)
            rows = conn.execute(
                f"""SELECT c.id,c.text FROM evidence_chunks c JOIN documents d ON d.id=c.document_id
                    WHERE d.project_id=? AND c.id IN ({marks})""",
                (project, *batch),
            )
            passages.update((row["id"], sentences(row["text"])) for row in rows)
    nodes = {n["id"]: n for n in graph["nodes"]}
    names = {
        key: [matching_text(name) for name in [node["label"], *node.get("aliases", [])] if name.strip()]
        for key, node in nodes.items()
    }
    for item in missing:
        refs = [ref for ref in references(item) if ref["id"] in passages]
        if "kind" in item:
            groups = [names[item["id"]]]
            fact = f"材料图谱将「{item['label']}」归为「{item['kind']}」。"
            if item.get("aliases"):
                fact += "材料中记录的别名包括" + "、".join(item["aliases"][:3]) + "。"
        else:
            a, b = item["from"], item["to"]
            groups = [names[a], names[b]]
            fact = f"材料记录了从「{nodes[a]['label']}」到「{nodes[b]['label']}」的“{item['label']}”关系。"
        item["summary"] = quoted_summary(refs, passages, groups) or {
            "text": fact, "method": "extractive", "source_ids": [ref["id"] for ref in refs[:1]],
        }
    return graph
