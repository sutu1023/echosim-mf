from fastapi.testclient import TestClient

from echosim.access import provision_user
from echosim.app import create_app
from echosim.db import connect
from echosim.model import ModelFailure, Reply
from test_report import ReportModel, completed_run
from test_simulation import new_run


class DialogueModel(ReportModel):
    def __init__(self):
        self.seen = []
        self.fail_role = None
        self.bad_alias = None

    def complete(self, purpose, instruction, data, max_tokens):
        if not purpose.startswith("dialogue."):
            return super().complete(purpose, instruction, data, max_tokens)
        self.seen.append(data)
        role = data.get("persona")
        if role and role["id"] == self.fail_role:
            raise ModelFailure("model_timeout", "模型等待超时。")
        if "木星" in data["question"]:
            return Reply({"supported": False, "text": "伪造的无关回答"})
        if self.bad_alias:
            return Reply(
                {
                    "supported": True,
                    "text": "根据" + self.bad_alias + "得出结论。",
                    "refs": [data["own_actions"][0]],
                }
            )
        refs = [data["own_actions"][0]] if role else [data["simulation"][0]["ref"]]
        return Reply(
            {
                "supported": True,
                "text": "推演中的发言记录了对程序信息的关注。",
                "refs": refs,
            }
        )


def post_question(client, uri, kind, question, roles=()):
    return client.post(
        uri, json={"kind": kind, "question": question, "role_ids": list(roles)}
    )


def test_report_questions_scoped_interviews_and_surveys(tmp_path, monkeypatch):
    path = tmp_path / "dialogue.sqlite"
    model = DialogueModel()
    app = create_app(path, model=model)
    with TestClient(app) as client, TestClient(app) as reviewer:
        base, run, environment = completed_run(app, client, path, model)
        uri = base + "/runs/" + run + "/dialogue"
        assert (
            post_question(client, uri, "report", "本次运行有什么分歧？").status_code
            == 409
        )
        assert client.post(base + "/runs/" + run + "/report").status_code == 200
        result = post_question(
            client, uri, "report", "请说明本次程序问题的来源。"
        ).json()
        assert (
            result["question"] == model.seen[-1]["question"]
            and result["answers"][0]["status"] == "answered"
        )
        assert client.get(uri + "/" + result["id"]).json() == result
        assert {"school", "student", "alumni", "parent", "media", "public"} == {
            r["id"] for r in client.get(uri).json()["roles"]
        }
        events = client.get(base + "/runs/" + run + "/events").json()
        ids = {e["id"]: e for e in events}
        roles = {e["role_id"] for e in events}

        def allowed(role):
            return {
                event_id
                for e in events
                if e["role_id"] == role
                for event_id in (e["id"], *e["visible_ids"], *e["memory_ids"])
            }

        role = min(sorted(roles), key=lambda key: len(allowed(key)))
        hidden = next(row for row in events if row["id"] not in allowed(role))
        answer = post_question(
            client, uri, "interview", "为什么决定作出该次发言？", [role]
        ).json()["answers"][0]
        assert (
            answer["status"] == "answered"
            and ids[answer["references"][0]["id"]]["role_id"] == role
        )
        data = model.seen[-1]
        assert {e["ref"] for e in data["simulation"]} == {
            "E" + str(ids[key]["ordinal"]) for key in allowed(role)
        }
        own_sources = {e["source_id"] for e in events if e["role_id"] == role}
        supplied = {
            client.get(base + "/evidence/chunks/" + key).json()["text"]
            for key in own_sources
        }
        assert {item["text"] for item in data["materials"]} == supplied
        model.bad_alias = "E" + str(hidden["ordinal"])
        rejected = post_question(
            client, uri, "interview", "另一条是什么？", [role]
        ).json()["answers"][0]
        assert (
            rejected["status"] == "failed"
            and rejected["error_code"] == "invalid_reference"
            and not rejected["references"]
        )
        model.bad_alias = None
        other_role = next(key for key in sorted(roles) if key != role)
        model.fail_role = other_role
        survey = post_question(
            client, uri, "survey", "你为什么关注程序？", [role, other_role]
        ).json()
        assert [a["role_id"] for a in survey["answers"]] == [role, other_role]
        assert [a["status"] for a in survey["answers"]] == ["answered", "failed"]
        assert survey["answers"][1]["error_code"] == "model_timeout"
        assert (
            model.seen[-1]["question"]
            == model.seen[-2]["question"]
            == survey["question"]
        )
        assert (
            post_question(client, uri, "survey", "重复", [role, role]).status_code
            == 422
        )
        assert (
            post_question(
                client, uri, "interview", "不在本次运行", ["invented-role"]
            ).status_code
            == 404
        )
        unrelated = post_question(client, uri, "report", "木星精准风速？").json()[
            "answers"
        ][0]
        assert unrelated["status"] == "insufficient" and unrelated["references"] == []
        prior = len(model.seen)
        client.patch(base + "/skills/opinion-assessment", json={"enabled": False})
        assert (
            post_question(
                client, uri, "interview", "停用时不发出模型调用", [role]
            ).status_code
            == 409
        )
        assert len(model.seen) == prior
        client.patch(base + "/skills/opinion-assessment", json={"enabled": True})
        monkeypatch.setenv("ECHOSIM_MCP_TIMEOUT_SECONDS", ".001")
        timed = post_question(client, uri, "report", "工具超时").json()["answers"][0]
        assert (
            timed["status"] == "failed"
            and timed["error_code"] == "tool_timeout"
            and len(model.seen) == prior
        )
        with connect(path) as conn:
            assert (
                conn.execute(
                    "SELECT result FROM research_traces WHERE request_id=?",
                    (timed["trace_id"],),
                ).fetchone()[0]
                == "timeout"
            )
        assert client.get(uri + "/" + result["id"]).json() == result
        foreign = new_run(client, base, environment, "unrelated")
        assert (
            client.get(
                base + "/runs/" + foreign + "/dialogue/" + result["id"]
            ).status_code
            == 404
        )
        other = client.post("/api/v1/projects", json={"name": "隔离"}).json()["id"]
        assert (
            client.get(
                "/api/v1/projects/" + other + "/runs/" + run + "/dialogue"
            ).status_code
            == 404
        )
        provision_user(path, "observer", "复核员", "reviewer", "example-only-password")
        reviewer.post(
            "/api/v1/auth/login",
            json={"username": "observer", "password": "example-only-password"},
        )
        assert reviewer.get(uri).status_code == 404
        client.post(base + "/reviewers", json={"username": "observer"})
        assert reviewer.get(uri + "/" + result["id"]).json() == result
        assert (
            post_question(reviewer, uri, "report", "复核员不能提问").status_code == 403
        )
