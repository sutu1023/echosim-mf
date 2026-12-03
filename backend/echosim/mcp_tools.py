"""Read-only MCP server for one trusted user, project and simulation run."""

import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path

from mcp import stdio_server, types
from mcp.server.lowlevel import Server

from .db import connect
from .evidence import search
from .simulation import read_events

SERVER_NAME = "echosim-evidence"
SERVER_VERSION = "1.1.0"


@dataclass(frozen=True)
class Scope:
    path: Path
    project: str
    run: str
    user: str
    role: str | None = None

    def authorized(self):
        with connect(self.path) as conn:
            return (
                conn.execute(
                    """SELECT 1 FROM members m JOIN runs r ON r.project_id=m.project_id
                   WHERE m.user_id=? AND m.project_id=? AND r.id=? AND r.status='completed'
                   AND (? IS NULL OR EXISTS(SELECT 1 FROM events e WHERE e.run_id=r.id AND e.role_id=?))""",
                    (self.user, self.project, self.run, self.role, self.role),
                ).fetchone()
                is not None
            )


TOOLS = [
    types.Tool(
        name="search_evidence",
        description="检索当前项目 PDF 原文，返回物理页码、材料片段及标识。",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 500}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    ),
    types.Tool(
        name="read_run_events",
        description="读取已绑定运行的模拟发言，可按事件标识定位。",
        input_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "minLength": 1, "maxLength": 120}
            },
            "additionalProperties": False,
        },
    ),
]


def response(data, failed=False):
    return types.CallToolResult(
        content=[
            types.TextContent(type="text", text=json.dumps(data, ensure_ascii=False))
        ],
        is_error=failed,
    )


def visible_events(scope):
    events = read_events(scope.path, scope.project, scope.run)
    if not scope.role:
        return events
    allowed = set()
    for own in events:
        if own["role_id"] == scope.role:
            allowed.update([own["id"], *own["visible_ids"], *own["memory_ids"]])
    return [
        {
            **item,
            "memory_ids": item["memory_ids"] if item["role_id"] == scope.role else [],
            "visible_ids": item["visible_ids"] if item["role_id"] == scope.role else [],
            "source_id": item["source_id"] if item["role_id"] == scope.role else None,
            "parent_id": item["parent_id"] if item["parent_id"] in allowed else None,
        }
        for item in events
        if item["id"] in allowed
    ]


def visible_sources(scope, query):
    hits = search(scope.path, scope.project, query, limit=8)
    if not scope.role:
        return hits
    # The original decisions were given these sources. Keep their stable chunk IDs pinned.
    source_ids = {
        e["source_id"] for e in visible_events(scope) if e["role_id"] == scope.role
    }
    if not source_ids:
        return []
    placeholders = ",".join("?" for _ in source_ids)
    with connect(scope.path) as conn:
        rows = conn.execute(
            f"""SELECT c.id,c.document_id,c.page,c.text,d.filename FROM evidence_chunks c
            JOIN documents d ON d.id=c.document_id WHERE d.project_id=? AND c.id IN ({placeholders}) ORDER BY c.id""",
            (scope.project, *sorted(source_ids)),
        ).fetchall()
    ranked = {row["id"]: row for row in hits if row["id"] in source_ids}
    for row in rows:
        ranked.setdefault(row["id"], dict(row))
    return list(ranked.values())[:8]


def dispatch(scope, name, arguments):
    if not scope.authorized():
        return response({"code": "scope_denied"}, True)
    if name == "search_evidence" and set(arguments) == {"query"}:
        query = arguments["query"]
        if isinstance(query, str) and 0 < len(query.strip()) <= 500:
            return response(visible_sources(scope, query.strip()))
    if name == "read_run_events" and set(arguments) <= {"event_id"}:
        event_id = arguments.get("event_id")
        if event_id is None or isinstance(event_id, str) and 0 < len(event_id) <= 120:
            events = visible_events(scope)
            return response(
                [
                    event
                    for event in events
                    if event_id is None or event["id"] == event_id
                ]
            )
    return response({"code": "invalid_tool_arguments"}, True)


async def serve(scope):
    async def list_tools(context, params):
        return types.ListToolsResult(tools=TOOLS)

    async def call_tool(context, params):
        return dispatch(scope, params.name, params.arguments or {})

    server = Server(
        SERVER_NAME,
        version=SERVER_VERSION,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(
        serve(
            Scope(
                Path(os.environ["ECHOSIM_DB_PATH"]),
                os.environ["ECHOSIM_MCP_PROJECT"],
                os.environ["ECHOSIM_MCP_RUN"],
                os.environ["ECHOSIM_MCP_USER"],
                os.getenv("ECHOSIM_MCP_ROLE") or None,
            )
        )
    )
