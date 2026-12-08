"""Export and import a portable, allowlisted recording of the official Wuhan case."""

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from .evidence import FIXTURES, official_case, read_pdf, split_page, tokenize
from .graph_summaries import sentence_parts
from .simulation import PLATFORM_ACTIONS

TEMPLATE = "wuhan-demo-v1.json.gz"
MANIFEST = "wuhan-demo-manifest.json"
TRACE_FIELDS = (
    "operation",
    "tool",
    "result",
    "item_count",
    "elapsed_ms",
    "skill_version",
    "server_version",
    "protocol_version",
    "created_at",
)
EVENT_FIELDS = (
    "ordinal",
    "platform",
    "round",
    "role_id",
    "category",
    "kind",
    "text",
    "parent_id",
    "source_id",
    "visible_ids",
    "memory_ids",
    "created_at",
)


def remap(value, identifiers):
    # The document and run prefixes are also used in chunk and event IDs and occasionally in prose.
    pattern = re.compile(
        "|".join(re.escape(key) for key in sorted(identifiers, key=len, reverse=True))
    )

    def replace(item):
        if isinstance(item, str):
            return pattern.sub(lambda match: identifiers[match.group()], item)
        if isinstance(item, list):
            return [replace(entry) for entry in item]
        if isinstance(item, dict):
            return {key: replace(entry) for key, entry in item.items()}
        return item

    return replace(value)


def select_columns(row, fields):
    return {field: row[field] for field in fields}


SOURCE_FIELDS = ("id", "document_id", "page", "filename")


def portable_content(kind, content):
    if kind == "graph":
        result = {}
        for key, fields in (
            ("nodes", ("id", "label", "kind")),
            ("edges", ("id", "from", "to", "label")),
        ):
            result[key] = [
                {
                    **select_columns(item, fields),
                    **({"aliases": item["aliases"]} if key == "nodes" and "aliases" in item else {}),
                    **({"summary": select_columns(item["summary"], ("text", "method", "source_ids"))}
                       if "summary" in item else {}),
                    "source": select_columns(item["source"], SOURCE_FIELDS),
                    "sources": [
                        select_columns(ref, SOURCE_FIELDS) for ref in item.get("sources", [item["source"]])
                    ],
                }
                for item in content[key]
            ]
        result["coverage"] = select_columns(
            content["coverage"],
            ("documents", "pages", "chunks", "batches", "chunk_ids"),
        )
        return result
    if kind == "environment":
        result = select_columns(
            content,
            (
                "question",
                "announcement",
                "announcement_kind",
                "platforms",
                "rounds",
                "graph_version",
                "model",
                "schedule_version",
                "profile",
                "steps_per_platform",
                "total_steps",
            ),
        )
        result["roles"] = [
            {
                **select_columns(
                    role,
                    (
                        "id",
                        "category",
                        "identity",
                        "focus",
                        "stance",
                        "graph_node",
                        "graph_label",
                    ),
                ),
                "source": select_columns(role["source"], SOURCE_FIELDS),
            }
            for role in content["roles"]
        ]
        return result
    if kind != "report":
        raise ValueError("未知的案例产物类型。")
    result = select_columns(
        content,
        ("run_id", "title", "citation_schema", "question", "model", "request_id"),
    )
    result["skill"] = select_columns(content["skill"], ("id", "name", "version"))
    result["sections"] = []
    for section in content["sections"]:
        part = select_columns(section, ("id", "title", "supported", "text"))
        part["references"] = []
        for ref in section["references"]:
            fields = (
                SOURCE_FIELDS
                if ref["kind"] == "material"
                else ("id", "ordinal", "platform", "round", "category")
            )
            part["references"].append(select_columns(ref, ("kind", *fields, "alias")))
        result["sections"].append(part)
    return result


def export(source, run_id, report_id, stages, output):
    conn = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN")
        run = conn.execute(
            "SELECT * FROM runs WHERE id=? AND status='completed'", (run_id,)
        ).fetchone()
        if not run:
            raise ValueError("所选真实运行尚未完成。")
        project = run["project_id"]

        def artifact(key, kind, scope=""):
            row = conn.execute(
                "SELECT * FROM artifacts WHERE id=? AND project_id=? AND kind=? AND scope=? AND status='complete'",
                (key, project, kind, scope),
            ).fetchone()
            if not row:
                raise ValueError("指定的运行及成功产物不匹配。")
            return {
                "model": row["model"],
                "created_at": row["created_at"],
                "content": portable_content(kind, json.loads(row["content"])),
            }

        env = artifact(run["environment_id"], "environment")
        graph_id = env["content"]["graph_version"]
        graph = artifact(graph_id, "graph")
        report = artifact(report_id, "report", run_id)
        doc = conn.execute(
            "SELECT id,sha256 FROM documents WHERE project_id=?", (project,)
        ).fetchall()
        if len(doc) != 1:
            raise ValueError("模板项目必须仅含官方材料。")
        events = []
        for row in conn.execute(
            "SELECT * FROM events WHERE run_id=? ORDER BY ordinal", (run_id,)
        ):
            entry = select_columns(row, EVENT_FIELDS)
            entry.update(
                visible_ids=json.loads(entry["visible_ids"]),
                memory_ids=json.loads(entry["memory_ids"]),
            )
            events.append(entry)
        traces = [
            select_columns(row, TRACE_FIELDS)
            for row in conn.execute(
                "SELECT * FROM research_traces WHERE project_id=? AND run_id=? AND request_id=? ORDER BY id",
                (project, run_id, report["content"]["request_id"]),
            )
        ]
        sample = remap(
            {
                "format": 1,
                "document_sha256": doc[0]["sha256"],
                "graph": graph,
                "environment": env,
                "events": events,
                "report": report,
                "traces": traces,
                "run": select_columns(run, ("created_at", "updated_at")),
            },
            {
                doc[0]["id"]: "@DOCUMENT@",
                graph_id: "@GRAPH@",
                run["environment_id"]: "@ENVIRONMENT@",
                run_id: "@RUN@",
                report_id: "@REPORT@",
                report["content"]["request_id"]: "@REQUEST@",
            },
        )
    finally:
        conn.close()
    raw = gzip.compress(
        json.dumps(sample, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0
    )
    manifest = {
        "format": 1,
        "sample_sha256": hashlib.sha256(raw).hexdigest(),
        "document_sha256": doc[0]["sha256"],
        "source_run": run_id,
        "source_graph": graph_id,
        "source_environment": run["environment_id"],
        "source_report": report_id,
        "model": report["model"],
        "recorded_at": report["created_at"],
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "implementation": stages,
    }
    validate(sample, original())
    (output / TEMPLATE).write_bytes(raw)
    (output / MANIFEST).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


@lru_cache(maxsize=1)
def original():
    filename, data = official_case()
    pages = read_pdf(data)
    chunks = {
        f"@DOCUMENT@-p{p}-s{i}": (p, text, " ".join(tokenize(text)))
        for p, page in enumerate(pages, 1)
        for i, text in enumerate(split_page(page), 1)
    }
    return filename, data, pages, chunks


def validate(sample, source):
    filename, pdf, pages, chunks = source

    def require(ok):
        if not ok:
            raise ValueError("案例模板中的数量、指纹或引用不一致。")

    require(
        sample["format"] == 1
        and sample["document_sha256"] == hashlib.sha256(pdf).hexdigest()
    )

    def citation(ref):
        require(
            ref["id"] in chunks
            and ref["document_id"] == "@DOCUMENT@"
            and ref["filename"] == filename
            and ref["page"] == chunks[ref["id"]][0]
        )

    graph, env, report = (
        sample[key]["content"] for key in ("graph", "environment", "report")
    )
    nodes = {n["id"] for n in graph["nodes"]}
    require(
        len(pages) == 25
        and len(chunks) == 53
        and set(graph["coverage"]["chunk_ids"]) == set(chunks)
    )
    require(len(graph["nodes"]) == len(nodes) and len(nodes) >= 100)
    for item in graph["nodes"] + graph["edges"]:
        refs = [item["source"], *item.get("sources", [])]
        for ref in refs:
            citation(ref)
        if "summary" in item:
            summary = item["summary"]
            require(isinstance(summary, dict) and summary.get("method") in ("model", "extractive"))
            require(isinstance(summary.get("text"), str) and bool(summary["text"].strip()))
            if "kind" in item:
                require(1 <= len(sentence_parts(summary["text"])) <= 2)
            ids = summary.get("source_ids")
            allowed = {ref["id"] for ref in refs}
            require(isinstance(ids, list) and bool(ids) and all(isinstance(i, str) and i in allowed for i in ids))
    require(
        all(
            e["from"] in nodes and e["to"] in nodes and e["from"] != e["to"]
            for e in graph["edges"]
        )
    )
    roles = {r["id"]: r for r in env["roles"]}
    require(
        env["graph_version"] == "@GRAPH@"
        and env["profile"] == "full"
        and env["rounds"] == 40
        and env["steps_per_platform"] == 4
        and env["total_steps"] == 320
        and len(roles) == len(env["roles"]) == 50
        and len({r["category"] for r in roles.values()}) == 6
    )
    for r in roles.values():
        require(r["graph_node"] in nodes)
        citation(r["source"])
    events = {}
    for i, e in enumerate(sample["events"], 1):
        require(
            i == e["ordinal"]
            and e["round"] == (i - 1) // 8 + 1
            and e["platform"] == env["platforms"][((i - 1) % 8) // 4]
        )
        require(
            e["role_id"] in roles
            and e["source_id"] == roles[e["role_id"]]["source"]["id"]
        )
        require(
            e["kind"] in PLATFORM_ACTIONS[e["platform"]] and bool(e["text"].strip())
        )
        require(
            all(
                k in events and events[k]["platform"] == e["platform"]
                for k in e["visible_ids"]
            )
        )
        require(
            all(
                k in events and events[k]["role_id"] == e["role_id"]
                for k in e["memory_ids"]
            )
        )
        require(
            (e["parent_id"] is None and e["kind"] in {"post", "thread"})
            or (
                e["kind"] not in {"post", "thread"}
                and e["parent_id"] in e["visible_ids"]
            )
        )
        events[f"@RUN@-{i:02}"] = e
    require(
        len(events) == 320 and {e["role_id"] for e in events.values()} == roles.keys()
    )
    require(
        report["run_id"] == "@RUN@"
        and report["request_id"] == "@REQUEST@"
        and len(report["sections"]) == 3
    )
    for part in report["sections"]:
        require(
            not part["supported"]
            or {r["kind"] for r in part["references"]} == {"material", "event"}
        )
        for r in part["references"]:
            if r["kind"] == "material":
                citation(r)
            else:
                require(
                    r["kind"] == "event"
                    and r["id"] in events
                    and r["ordinal"] == events[r["id"]]["ordinal"]
                )
    require(
        {
            t["tool"]
            for t in sample["traces"]
            if t["result"] == "success" and t["operation"] == "tools/call"
        }
        >= {"search_evidence", "read_run_events"}
    )


def read_template(directory=FIXTURES):
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf8"))
    raw = (directory / TEMPLATE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["sample_sha256"]:
        raise ValueError("案例模板的文件指纹不匹配。")
    sample = json.loads(gzip.decompress(raw))
    if (
        manifest["format"] != sample["format"]
        or manifest["document_sha256"] != sample["document_sha256"]
        or manifest["model"] != sample["report"]["model"]
        or manifest["recorded_at"] != sample["report"]["created_at"]
        or not all(
            re.fullmatch(r"[a-f0-9]{32}", manifest[key])
            for key in (
                "source_run",
                "source_graph",
                "source_environment",
                "source_report",
            )
        )
        or not all(
            re.fullmatch(r"[a-f0-9]{40}", sha)
            for sha in manifest["implementation"].values()
        )
    ):
        raise ValueError("案例模板的来源清单不匹配。")
    validate(sample, original())
    return sample


def install(conn, project, analyst, sample):
    ids = {
        f"@{label}@": uuid4().hex
        for label in ("DOCUMENT", "GRAPH", "ENVIRONMENT", "RUN", "REPORT", "REQUEST")
    }
    sample = remap(sample, ids)
    doc, graph, env, run, report, request = (
        ids[f"@{name}@"]
        for name in ("DOCUMENT", "GRAPH", "ENVIRONMENT", "RUN", "REPORT", "REQUEST")
    )
    filename, pdf, pages, chunks = original()
    conn.execute(
        "INSERT INTO documents(id,project_id,filename,sha256,page_count,byte_count,original) VALUES (?,?,?,?,?,?,?)",
        (doc, project, filename, sample["document_sha256"], len(pages), len(pdf), pdf),
    )
    conn.executemany(
        "INSERT INTO document_pages VALUES (?,?,?)",
        [(doc, i, p) for i, p in enumerate(pages, 1)],
    )
    for key, (page, text, tokens) in chunks.items():
        row = conn.execute(
            "INSERT INTO evidence_chunks VALUES (?,?,?,?)",
            (key.replace("@DOCUMENT@", doc), doc, page, text),
        )
        conn.execute(
            "INSERT INTO evidence_fts(rowid,tokens) VALUES (?,?)",
            (row.lastrowid, tokens),
        )

    def record(key, kind, scope, req, row):
        conn.execute(
            """INSERT INTO artifacts(id,project_id,kind,scope,status,model,request_id,content,created_at)
                        VALUES (?,?,?,?,'complete',?,?,?,?)""",
            (
                key,
                project,
                kind,
                scope,
                row["model"],
                req,
                json.dumps(row["content"], ensure_ascii=False),
                row["created_at"],
            ),
        )

    record(graph, "graph", "", uuid4().hex, sample["graph"])
    full = sample["environment"]
    by_category = {}
    for role in full["content"]["roles"]:
        by_category.setdefault(role["category"], role)
    quick = {
        **full,
        "content": {
            **full["content"],
            "roles": list(by_category.values()),
            "profile": "quick",
            "rounds": 2,
            "steps_per_platform": 2,
            "total_steps": 8,
        },
    }
    record(uuid4().hex, "environment", "", uuid4().hex, quick)
    record(env, "environment", "", uuid4().hex, full)
    conn.execute(
        """INSERT INTO runs(id,project_id,environment_id,idempotency_key,status,rounds,total_steps,completed_steps,created_at,updated_at)
                    VALUES (?,?,?,?,'completed',40,320,320,?,?)""",
        (
            run,
            project,
            env,
            "preloaded-" + run,
            sample["run"]["created_at"],
            sample["run"]["updated_at"],
        ),
    )
    conn.execute("INSERT INTO jobs(run_id,status) VALUES (?,'completed')", (run,))
    for e in sample["events"]:
        row = dict(
            e,
            id=f"{run}-{e['ordinal']:02}",
            run_id=run,
            visible_ids=json.dumps(e["visible_ids"]),
            memory_ids=json.dumps(e["memory_ids"]),
        )
        conn.execute(
            """INSERT INTO events(id,run_id,ordinal,platform,round,role_id,category,kind,text,parent_id,source_id,visible_ids,memory_ids,created_at)
                        VALUES (:id,:run_id,:ordinal,:platform,:round,:role_id,:category,:kind,:text,:parent_id,:source_id,:visible_ids,:memory_ids,:created_at)""",
            row,
        )
    sample["report"]["content"]["preloaded"] = True
    record(report, "report", run, request, sample["report"])
    conn.execute(
        "INSERT INTO report_progress VALUES (?,?,?)", (request, "预载案例已完成", 3)
    )
    for trace in sample["traces"]:
        row = dict(
            trace, project_id=project, run_id=run, user_id=analyst, request_id=request
        )
        columns = ("project_id", "run_id", "user_id", "request_id", *TRACE_FIELDS)
        conn.execute(
            f"INSERT INTO research_traces({','.join(columns)}) VALUES ({','.join(':' + k for k in columns)})",
            row,
        )
    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="导出去标识的真实武大案例模板")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--stage", action="append", required=True, help="阶段=受测提交")
    parser.add_argument("--output", type=Path, default=FIXTURES)
    args = parser.parse_args()
    export(
        args.source,
        args.run,
        args.report,
        dict(value.split("=", 1) for value in args.stage),
        args.output,
    )
