from collections import Counter
from fastapi.testclient import TestClient
from echosim.app import create_app
from echosim.db import connect
from echosim.simulation import work_once
from test_queue import prepared
from test_simulation import Decisions, new_run


def test_resume_keeps_positions_memory_and_read_only_replay(tmp_path):
    path = tmp_path / "recovery.db"
    model = Decisions()
    app = create_app(path, model=model)
    with TestClient(app) as client:
        base, env = prepared(app, client, path, rounds=4)
        rid = new_run(client, base, env, "four")
        uri = base + "/runs/" + rid
        for _ in range(5):
            work_once(path, model, "worker-lost")
        first = client.get(uri + "/events").json()
        assert len(first) == 5
        assert not work_once(path, model, "worker-new")
        with connect(path) as conn:
            conn.execute("UPDATE jobs SET lease_until=0 WHERE run_id=?", (rid,))
        work_once(path, model, "worker-new")
        model.wrong = "timeout"
        work_once(path, model, "worker-new")
        assert client.get(uri).json()["status"] == "failed"
        other = client.post("/api/v1/projects", json={"name": "另一个项目"}).json()[
            "id"
        ]
        assert (
            client.post(
                "/api/v1/projects/" + other + "/runs/" + rid + "/resume"
            ).status_code
            == 404
        )
        assert (
            client.get(
                "/api/v1/projects/" + other + "/runs/" + rid + "/replay"
            ).status_code
            == 404
        )
        assert client.post(uri + "/resume").status_code == 202
        model.wrong = None
        while work_once(path, model, "worker-new"):
            pass

        def count_calls():
            with connect(path) as conn:
                return conn.execute(
                    "SELECT count(*) FROM model_calls WHERE run_id=?", (rid,)
                ).fetchone()[0]

        calls = count_calls()
        a = client.get(uri + "/replay").json()
        b = client.get(uri + "/replay").json()
        assert a == b and count_calls() == calls
        events = a["events"]
        assert (
            events[:5] == first
            and len(set(e["id"] for e in events)) == len(events) == 16
        )
        assert list(range(1, 17)) == [e["ordinal"] for e in events]
        assert set(Counter((e["platform"], e["round"]) for e in events).values()) == {2}
        before = {e["id"]: e for e in events}
        assert any(e["memory_ids"] for e in events)
        for e in events:
            for old in e["memory_ids"]:
                assert (
                    before[old]["role_id"] == e["role_id"]
                    and before[old]["ordinal"] < e["ordinal"]
                )
