from fastapi.testclient import TestClient
from echosim.app import create_app
from echosim.access import provision_user
from echosim.environment import QUESTION, ROLES
from echosim.model import Reply
from test_graph import GraphModel, create_project


class CastModel(GraphModel):
    incomplete = False

    def complete(self, purpose, instruction, data, max_tokens):
        if purpose == "graph":
            return super().complete(purpose, instruction, data, max_tokens)
        result = [
            {
                "key": key,
                "identity": role["name"],
                "focus": "信息透明",
                "stance": "等待回应",
                "source": role["evidence"][0]["source"],
            }
            for key, role in data["roles"].items()
        ]
        return Reply({"roles": result[:-1] if self.incomplete else result})


def test_immutable_cast_snapshots_and_permissions(tmp_path):
    path = tmp_path / "cast.db"
    model = CastModel()
    app = create_app(path, model=model)
    with TestClient(app) as client, TestClient(app) as reader:
        base = create_project(app, client, path)
        uri = base + "/environments"
        assert client.post(uri, json={}).status_code == 409
        client.post(base + "/documents/case")
        client.post(base + "/graph")
        model.incomplete = True
        assert (
            client.post(uri, json={}).status_code == 502
            and client.get(uri).json() == []
        )
        model.incomplete = False
        a = client.post(uri, json={}).json()
        b = client.post(uri, json={"rounds": 2}).json()
        assert (
            a["question"] == QUESTION
            and a["announcement_kind"] == "hypothesis"
            and set(a["platforms"]) == {"shortpost", "forum"}
        )
        assert [p["category"] for p in a["roles"]] == list(ROLES.values())
        for profile in a["roles"]:
            assert (
                client.get(
                    base + "/evidence/chunks/" + profile["source"]["id"]
                ).status_code
                == 200
            )
        assert a["id"] != b["id"] and a["rounds"] == 4 and b["rounds"] == 2
        for invalid in (0, -2, "2.5", 1.3, True):
            assert client.post(uri, json={"rounds": invalid}).status_code == 422
        assert (
            len(client.get(uri).json()) == 2
            and client.get(uri + "/" + a["id"]).json() == a
        )
        provision_user(path, "other", "复核", "reviewer", "local-test-password")
        reader.post(
            "/api/v1/auth/login",
            json={"username": "other", "password": "local-test-password"},
        )
        assert reader.get(uri + "/" + a["id"]).status_code == 404
        client.post(base + "/reviewers", json={"username": "other"})
        assert reader.get(uri + "/" + a["id"]).status_code == 200
        assert reader.post(uri, json={}).status_code == 403
