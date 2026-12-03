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
SERVER_VERSION = "1.0.0"


@dataclass(frozen=True)
class Scope:
    path: Path
    project: str
    run: str
    user: str

    def authorized(self):
        with connect(self.path) as conn:
            return (
                conn.execute(
                    """SELECT 1 FROM members m JOIN runs r ON r.project_id=m.project_id
                   WHERE m.user_id=? AND m.project_id=? AND r.id=? AND r.status='completed'""",
                    (self.user, self.project, self.run),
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


def dispatch(scope, name, arguments):
    if not scope.authorized():
        return response({"code": "scope_denied"}, True)
    if name == "search_evidence" and set(arguments) == {"query"}:
        query = arguments["query"]
        if isinstance(query, str) and 0 < len(query.strip()) <= 500:
            return response(search(scope.path, scope.project, query.strip(), limit=8))
    if name == "read_run_events" and set(arguments) <= {"event_id"}:
        event_id = arguments.get("event_id")
        if event_id is None or isinstance(event_id, str) and 0 < len(event_id) <= 120:
            events = read_events(scope.path, scope.project, scope.run)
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
            )
        )
    )
