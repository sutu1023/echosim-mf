from collections import Counter

from fastapi.testclient import TestClient

from echosim.app import create_app
from echosim.model import Reply
from echosim.simulation import work_once
from test_graph import create_project
from test_simulation import Decisions, new_run


class ExpandedModel(Decisions):
    def complete(self, purpose, instruction, data, max_tokens):
        if purpose == "graph":
            sources = list(data["sources"])
            nodes = [{"id": "u", "label": "武汉大学", "aliases": ["武大"], "kind": "高校", "source": sources[0]}]
            edges = []
            for alias, row in data["sources"].items():
                for loc, label in enumerate([row["text"][:24], row["text"][-24:]]):
                    key = f"{alias}-{loc}"
                    nodes.append({"id": key, "label": label, "kind": "主题", "source": alias})
                    edges.append({"from": "u", "to": key, "label": "讨论", "source": alias})
            return Reply({"nodes": nodes, "edges": edges})
        if purpose == "cast":
            return Reply({"roles": [
                {"key": key, "identity": row["name"] + key, "focus": "程序", "stance": "等待回应",
                 "source": row["evidence"][0]["source"]} for key, row in data["roles"].items()
            ]})
        if purpose == "decision" and "allowed_actions" in data:
            parents = data["eligible_parents"]
            return Reply({"role_id": data["role_id"], "platform": data["platform"],
                          "action": data["allowed_actions"][-1], "parent": parents[-1] if parents else None,
                          "text": "我关注前面发言中可核验的程序问题。"})
        return super().complete(purpose, instruction, data, max_tokens)


def test_expanded_profiles_schedule_and_threads(tmp_path):
    # GRF-006, ENV-001/003/006, SIM-005/007, RUN-001/005
    path = tmp_path / "expanded.db"
    model = ExpandedModel()
    app = create_app(path, model=model)
    with TestClient(app) as client:
        base = create_project(app, client, path)
        client.post(base + "/documents/case").raise_for_status()
        graph = client.post(base + "/graph").json()
        data = graph["content"]
        assert data["coverage"]["pages"] == 25 and len(set(data["coverage"]["chunk_ids"])) == 53
        assert len(data["nodes"]) >= 100
        assert len(next(n for n in data["nodes"] if n["label"] == "武汉大学")["sources"]) == 27
        for profile, rounds, slots, actors in [("quick", 2, 2, 6), ("full", 40, 4, 50)]:
            env = client.post(base + "/environments", json={"profile": profile}).json()
            assert len({p["identity"] for p in env["roles"]}) == actors
            assert len({p["category"] for p in env["roles"]}) == 6
            assert all(p["graph_node"] in {n["id"] for n in data["nodes"]} for p in env["roles"])
            run = new_run(client, base, env, profile)
            uri = base + "/runs/" + run
            count = 2 * rounds * slots
            assert client.get(uri).json()["total_steps"] == count
            for _ in range(count):
                assert work_once(path, model, "worker")
            events = client.get(uri + "/replay").json()["events"]
            assert [e["ordinal"] for e in events] == list(range(1, count + 1))
            assert set(Counter((e["round"], e["platform"]) for e in events).values()) == {slots}
            assert len({e["role_id"] for e in events}) == actors
            by_id = {e["id"]: e for e in events}
            assert any(e["parent_id"] and by_id[e["parent_id"]]["parent_id"] for e in events)
            for e in events:
                assert len(e["visible_ids"]) <= 11 and len(e["memory_ids"]) <= 4
                assert all(by_id[k]["ordinal"] < e["ordinal"] and by_id[k]["platform"] == e["platform"] for k in e["visible_ids"])
                assert all(by_id[k]["role_id"] == e["role_id"] for k in e["memory_ids"])
            assert client.get(uri + "/events", params={"after": count - 1}).json() == [events[-1]]
            assert client.get(uri + "/events/" + events[-1]["id"]).json() == events[-1]
