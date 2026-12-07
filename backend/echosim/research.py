"""Scoped MCP client and recorded protocol calls for report and dialogue research."""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client

from .db import connect
from .mcp_tools import SERVER_NAME, Scope
from .model import ModelFailure

SKILL_DIRECTORY = Path(__file__).parent / "skills/opinion-assessment"
revision = json.loads((SKILL_DIRECTORY / "v1.1.json").read_text(encoding="utf-8"))
SKILL = {
    **json.loads((SKILL_DIRECTORY / revision["extends"]).read_text(encoding="utf-8")),
    **revision,
}
SKILL_ID = SKILL["id"]
SKILL_NAME = SKILL["name"]
SKILL_VERSION = SKILL["version"]


def skill(path, project):
    with connect(path) as conn:
        row = conn.execute(
            "SELECT enabled FROM project_skills WHERE project_id=? AND skill_id=?",
            (project, SKILL_ID),
        ).fetchone()
    return {
        "id": SKILL_ID,
        "name": SKILL_NAME,
        "version": SKILL_VERSION,
        "enabled": bool(row["enabled"]) if row else True,
    }


def trace(path, project, run, request_id):
    with connect(path) as conn:
        return [
            dict(row)
            for row in conn.execute(
                """SELECT request_id,operation,tool,result,item_count,elapsed_ms,skill_version,server_version,protocol_version,created_at
               FROM research_traces WHERE project_id=? AND run_id=? AND request_id=? ORDER BY id""",
                (project, run, request_id),
            )
        ]


def record(scope, request_id, operation, tool, result, count, start, server, protocol):
    with connect(scope.path) as conn:
        conn.execute(
            """INSERT INTO research_traces
            (project_id,run_id,user_id,request_id,operation,tool,result,item_count,elapsed_ms,skill_version,server_version,protocol_version)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                scope.project,
                scope.run,
                scope.user,
                request_id,
                operation,
                tool,
                result,
                count,
                round((time.monotonic() - start) * 1000),
                SKILL_VERSION,
                server,
                protocol,
            ),
        )


async def retrieve(scope, request_id, query):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "echosim.mcp_tools"],
        env={
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "ECHOSIM_DB_PATH": str(scope.path.resolve()),
            "ECHOSIM_MCP_PROJECT": scope.project,
            "ECHOSIM_MCP_RUN": scope.run,
            "ECHOSIM_MCP_USER": scope.user,
            "ECHOSIM_MCP_ROLE": scope.role or "",
        },
    )
    operation, tool = "initialize", ""
    server, protocol = "", ""
    started = time.monotonic()
    try:
        async with asyncio.timeout(
            float(os.getenv("ECHOSIM_MCP_TIMEOUT_SECONDS", "15"))
        ):
            async with (
                stdio_client(params) as (reader, writer),
                ClientSession(reader, writer) as client,
            ):
                result = await client.initialize()
                server, protocol = (
                    result.server_info.version,
                    str(result.protocol_version),
                )
                if result.server_info.name != SERVER_NAME:
                    raise ValueError("unexpected server")
                record(
                    scope,
                    request_id,
                    operation,
                    tool,
                    "success",
                    1,
                    started,
                    server,
                    protocol,
                )
                operation, started = "tools/list", time.monotonic()
                listed = await client.list_tools()
                names = {item.name for item in listed.tools}
                if not set(SKILL["required_tools"]) <= names:
                    raise ValueError("missing required tools")
                record(
                    scope,
                    request_id,
                    operation,
                    tool,
                    "success",
                    len(names),
                    started,
                    server,
                    protocol,
                )
                operation = "tools/call"
                output = {}
                arguments = {"search_evidence": {"query": query}, "read_run_events": {"sample": True}}
                for tool in SKILL["required_tools"]:
                    args = arguments[tool]
                    started = time.monotonic()
                    reply = await client.call_tool(tool, args)
                    if reply.is_error or len(reply.content) != 1:
                        raise ValueError("tool refused request")
                    items = json.loads(reply.content[0].text)
                    if not isinstance(items, list):
                        raise ValueError("invalid tool output")
                    output[tool] = items
                    record(
                        scope,
                        request_id,
                        operation,
                        tool,
                        "success",
                        len(items),
                        started,
                        server,
                        protocol,
                    )
                return output
    except TimeoutError as exc:
        record(
            scope, request_id, operation, tool, "timeout", 0, started, server, protocol
        )
        raise ModelFailure("tool_timeout", "MCP 取证超时，可重新生成。") from exc
    except Exception as exc:
        record(
            scope, request_id, operation, tool, "failed", 0, started, server, protocol
        )
        raise ModelFailure(
            "tool_unavailable", "MCP 取证失败，请检查工具状态后重试。"
        ) from exc


def collect(scope: Scope, request_id: str, query: str):
    return asyncio.run(retrieve(scope, request_id, query))


def catalog(data):
    """The model can select short aliases; only the server can resolve actual evidence IDs."""
    documents = {f"D{i}": row for i, row in enumerate(data["search_evidence"], 1)}
    events = {f"E{row['ordinal']}": row for row in data["read_run_events"]}
    return documents, events


def model_context(documents, events):
    return {
        "materials": [
            {"ref": key, "page": row["page"], "text": row["text"]}
            for key, row in documents.items()
        ],
        "simulation": [
            {
                "ref": key,
                **{f: row[f] for f in ("category", "platform", "round", "text")},
            }
            for key, row in events.items()
        ],
    }


def citations(model_refs, documents, events):
    if (
        not isinstance(model_refs, list)
        or not 1 <= len(model_refs) <= 8
        or any(not isinstance(ref, str) for ref in model_refs)
    ):
        raise ModelFailure("invalid_reference", "模型未提供有效的证据引用。")
    result = []
    for ref in dict.fromkeys(model_refs):
        if ref in documents:
            row = documents[ref]
            result.append(
                {
                    "kind": "material",
                    **{k: row[k] for k in ("id", "document_id", "page", "filename")},
                }
            )
        elif ref in events:
            row = events[ref]
            result.append(
                {
                    "kind": "event",
                    **{
                        k: row[k]
                        for k in ("id", "ordinal", "platform", "round", "category")
                    },
                }
            )
        else:
            raise ModelFailure(
                "invalid_reference", "模型提供了本次取证范围外的引用，已停止发布。"
            )
    return result
