import asyncio
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters, stdio_client
import json
import sys
from pathlib import Path

from echosim.access import provision_user
from echosim.app import create_app
from echosim.db import connect
from echosim.model import ModelFailure, Reply
from echosim.simulation import work_once
from test_queue import prepared
from test_simulation import Decisions, new_run


class ReportModel(Decisions):
    report_fault = None

    def complete(self, purpose, instruction, data, max_tokens):
        if not purpose.startswith("report."):
            return super().complete(purpose, instruction, data, max_tokens)
        if self.report_fault == "timeout":
            raise ModelFailure("model_timeout", "模型取证测试超时。")
        if self.report_fault == "unsupported":
            return Reply({"supported": False, "text": "不应发布的断言"})
        refs = [data["materials"][0]["ref"], data["simulation"][0]["ref"]]
        if self.report_fault == "prose_invalid":
            return Reply(
                {
                    "supported": True,
                    "text": "按材料Ｄ９９９和模拟发言Ｅ９９９，所有人均同意。",
                    "refs": refs,
                }
            )
        if self.report_fault == "prose_additional":
            return Reply(
                {
                    "supported": True,
                    "text": "由材料D2与发言E4可见程序争议仍受关注。",
                    "refs": refs,
                }
            )
        if self.report_fault == "foreign":
            refs[1] = "E999"
        return Reply(
            {
                "supported": True,
                "text": "材料与本次模拟均提出了程序问题。",
                "refs": refs,
            }
        )


def completed_run(app, client, path, model):
    base, env = prepared(app, client, path)
    run = new_run(client, base, env, "test-report")
    while work_once(path, model, "worker"):
        pass
    return base, run, env


async def direct_tool(path, project, run, user, calls):
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "echosim.mcp_tools"],
        env={
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "backend"),
            "ECHOSIM_DB_PATH": str(path),
            "ECHOSIM_MCP_PROJECT": project,
            "ECHOSIM_MCP_RUN": run,
            "ECHOSIM_MCP_USER": user,
        },
    )
    async with (
        stdio_client(server) as (reader, writer),
        ClientSession(reader, writer) as client,
    ):
        await client.initialize()
        outputs = []
        for name, args in calls:
            res = await client.call_tool(name, args)
            outputs.append((res.is_error, json.loads(res.content[0].text)))
        return outputs


def test_grounded_report_and_mcp_scope(tmp_path):
    path = tmp_path / "report.sqlite"
    model = ReportModel()
    app = create_app(path, model=model)
    with TestClient(app) as client, TestClient(app) as reviewer:
        base, run, env = completed_run(app, client, path, model)
        project = base.rsplit("/", 1)[-1]
        uri = base + "/runs/" + run + "/report"
        out = client.post(uri)
        assert out.status_code == 200, out.text
        result = out.json()
        assert result == client.get(uri).json()
        assert (
            result["content"]["skill"]["version"]
            and result["progress"]["completed"] == 3
        )
        assert [
            t["tool"] for t in result["trace"] if t["operation"] == "tools/call"
        ] == ["search_evidence", "read_run_events"]
        assert all(
            t["result"] == "success" and t["protocol_version"] for t in result["trace"]
        )
        for section in result["content"]["sections"]:
            doc, event = section["references"]
            assert (
                client.get(base + "/evidence/chunks/" + doc["id"]).json()["page"]
                == doc["page"]
            )
            assert (
                client.get(base + "/runs/" + run + "/events/" + event["id"]).json()[
                    "ordinal"
                ]
                == event["ordinal"]
            )
        other = client.post("/api/v1/projects", json={"name": "另一个项目"}).json()[
            "id"
        ]
        assert (
            client.get(
                "/api/v1/projects/" + other + "/runs/" + run + "/report"
            ).status_code
            == 404
        )
        uid = provision_user(
            path, "reader", "复核员", "reviewer", "example-only-password"
        )
        reviewer.post(
            "/api/v1/auth/login",
            json={"username": "reader", "password": "example-only-password"},
        )
        assert reviewer.get(uri).status_code == 404
        client.post(base + "/reviewers", json={"username": "reader"})
        assert reviewer.get(uri).json()["content"] == result["content"]
        assert reviewer.post(uri).status_code == 403
        foreign_run = new_run(client, base, env, "unrelated")
        assert client.post(base + "/runs/" + foreign_run + "/report").status_code == 409
        outputs = asyncio.run(
            direct_tool(
                path,
                project,
                run,
                uid,
                [
                    ("read_run_events", {"event_id": foreign_run + "-01"}),
                    ("read_run_events", {"run_id": foreign_run}),
                    ("search_evidence", {"query": "武大", "project_id": other}),
                ],
            )
        )
        assert outputs[0] == (False, []) and outputs[1][0] and outputs[2][0]
        assert asyncio.run(
            direct_tool(path, other, run, uid, [("read_run_events", {})])
        )[0][0]


def test_report_dependency_failures_and_recovery(tmp_path, monkeypatch):
    path = tmp_path / "failure.sqlite"
    model = ReportModel()
    app = create_app(path, model=model)
    with TestClient(app) as client:
        base, run, _ = completed_run(app, client, path, model)
        uri = base + "/runs/" + run + "/report"
        key = base + "/skills/opinion-assessment"
        assert client.patch(key, json={"enabled": False}).json()["enabled"] is False
        assert client.post(uri).status_code == 409
        with connect(path) as conn:
            assert not conn.execute(
                "SELECT 1 FROM model_calls WHERE purpose LIKE 'report.%'"
            ).fetchone()
        assert client.patch(key, json={"enabled": True}).json()["enabled"]
        monkeypatch.setenv("ECHOSIM_MCP_TIMEOUT_SECONDS", ".001")
        failed = client.post(uri)
        assert (
            failed.status_code == 504
            and failed.json()["detail"]["code"] == "tool_timeout"
        )
        assert client.get(uri).json()["trace"][-1]["result"] == "timeout"
        monkeypatch.delenv("ECHOSIM_MCP_TIMEOUT_SECONDS")
        model.report_fault = "foreign"
        assert client.post(uri).json()["detail"]["code"] == "invalid_reference"
        assert client.get(uri).json()["content"] is None
        model.report_fault = "timeout"
        assert client.post(uri).status_code == 504
        model.report_fault = "unsupported"
        result = client.post(uri).json()["content"]
        assert all(
            not item["references"] and "依据不足" in item["text"]
            for item in result["sections"]
        )
        model.report_fault = None
        good = client.post(uri).json()
        assert good["status"] == "complete"
        model.report_fault = "foreign"
        assert client.post(uri).status_code == 502
        assert client.get(uri).json()["content"] == good["content"]


def test_prose_citations_on_publish_and_old_report_read(tmp_path):
    path = tmp_path / "prose.sqlite"
    model = ReportModel()
    app = create_app(path, model=model)
    with TestClient(app) as client:
        base, run, _ = completed_run(app, client, path, model)
        uri = base + "/runs/" + run + "/report"
        model.report_fault = "prose_invalid"
        failed = client.post(uri)
        assert (
            failed.status_code == 502
            and failed.json()["detail"]["code"] == "invalid_reference"
        )
        model.report_fault = "prose_additional"
        result = client.post(uri).json()
        content = result["content"]
        assert all(
            {r["alias"] for r in part["references"]} == {"D1", "E1", "D2", "E4"}
            for part in content["sections"]
        )
        del content["citation_schema"]
        for part in content["sections"]:
            part["references"] = [
                {k: v for k, v in ref.items() if k != "alias"}
                for ref in part["references"][:2]
            ]
        content["sections"][1]["text"] = "依据D999及E999，各角色一致同意。"
        with connect(path) as conn:
            conn.execute(
                "UPDATE artifacts SET content=? WHERE id=?",
                (json.dumps(content, ensure_ascii=False), result["version_id"]),
            )
        old = client.get(uri).json()["content"]["sections"]
        assert {ref["alias"] for ref in old[0]["references"]} == {
            "D1",
            "E1",
            "D2",
            "E4",
        }
        assert (
            old[1]["supported"] is False
            and old[1]["references"] == []
            and "999" not in old[1]["text"]
        )
