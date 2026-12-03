import pytest
from fastapi.testclient import TestClient
from echosim.app import create_app
from echosim.access import provision_user
from echosim.model import ModelFailure, Reply
from echosim.simulation import work_once
from test_queue import prepared
from test_cast import CastModel


class Decisions(CastModel):
    wrong = None

    def complete(self, purpose, instruction, data, max_tokens):
        if purpose != "decision":
            return super().complete(purpose, instruction, data, max_tokens)
        if self.wrong == "timeout":
            raise ModelFailure("model_timeout", "供应商超时。")
        parent = data["eligible_parents"][0] if data["eligible_parents"] else None
        result = {
            "role_id": data["role_id"],
            "platform": data["platform"],
            "action": data["action"],
            "text": "材料提出的程序问题值得回应。",
            "parent": parent,
        }
        if self.wrong == "target":
            result["parent"] = "other-run-event"
        if self.wrong == "action":
            result["action"] = "unsupported"
        return Reply(result)


def new_run(client, base, env, key):
    return client.post(
        base + "/runs", json={"environment_id": env["id"], "idempotency_key": key}
    ).json()["run_id"]


def test_two_real_channels_and_scoped_events(tmp_path):
    path = tmp_path / "events.db"
    model = Decisions()
    app = create_app(path, model=model)
    with TestClient(app) as client, TestClient(app) as other:
        base, env = prepared(app, client, path)
        run = new_run(client, base, env, "live")
        for _ in range(8):
            assert work_once(path, model, "w")
        uri = base + "/runs/" + run
        assert client.get(uri).json()["status"] == "completed"
        events = client.get(uri + "/events").json()
        assert len(events) == 8
        saved = {e["id"]: e for e in events}
        for platform, kind in [("shortpost", "repost"), ("forum", "reply")]:
            feed = [e for e in events if e["platform"] == platform]
            assert {e["round"] for e in feed} == {1, 2}
            replies = [e for e in feed if e["kind"] == kind]
            assert replies
            for e in replies:
                p = saved[e["parent_id"]]
                assert (
                    p["platform"] == e["platform"]
                    and p["run_id"] == run
                    and p["ordinal"] < e["ordinal"]
                )
                assert client.get(uri + "/events/" + p["id"]).json() == p
        provision_user(path, "reviewer", "复核", "reviewer", "local-test-password")
        other.post(
            "/api/v1/auth/login",
            json={"username": "reviewer", "password": "local-test-password"},
        )
        assert other.get(uri + "/events").status_code == 404
        client.post(base + "/reviewers", json={"username": "reviewer"})
        assert other.get(uri + "/events").json() == events
        for fault in ("timeout", "action", "target"):
            bad = new_run(client, base, env, fault)
            model.wrong = fault
            assert work_once(path, model, "w")
            assert client.get(base + "/runs/" + bad).json()["status"] == "failed"
            assert client.get(base + "/runs/" + bad + "/events").json() == []
