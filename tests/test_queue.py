from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from fastapi.testclient import TestClient
from echosim.app import create_app
from echosim.access import provision_user
from echosim.db import connect
from test_cast import CastModel
from test_graph import create_project


def prepared(app, client, path, rounds=2):
    base = create_project(app, client, path)
    client.post(base + "/documents/case")
    client.post(base + "/graph")
    env = client.post(base + "/environments", json={"rounds": rounds}).json()
    return base, env


def test_concurrent_enqueue_rollback_and_scope(tmp_path):
    path = tmp_path / "queue.db"
    app = create_app(path, model=CastModel())
    with TestClient(app) as client, TestClient(app) as outsider:
        base, env = prepared(app, client, path)
        uri = base + "/runs"

        def fail():
            raise RuntimeError("injected between run and job")

        app.state.enqueue_hook = fail
        args = {
            "json": {"environment_id": env["id"]},
            "headers": {"Idempotency-Key": "test-stable"},
        }
        broken = client.post(uri, **args)
        assert broken.status_code == 503
        with connect(path) as conn:
            assert conn.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
            assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
            assert (
                conn.execute(
                    "SELECT result FROM audit_events WHERE request_id=?",
                    (broken.headers["x-request-id"],),
                ).fetchone()[0]
                == "rolled_back"
            )
        app.state.enqueue_hook = None
        barrier = Barrier(20)

        def submit(_):
            barrier.wait(timeout=8)
            response = client.post(uri, **args)
            assert response.status_code == 202
            return response.json()["run_id"]

        with ThreadPoolExecutor(max_workers=20) as pool:
            ids = set(pool.map(submit, range(20)))
        assert len(ids) == 1
        key = ids.pop()
        with connect(path) as conn:
            assert (
                conn.execute("SELECT count(*) FROM runs").fetchone()[0] == 1
                and conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1
            )
        assert client.get(uri + "/" + key).json()["status"] == "queued"
        other_project = client.post(
            "/api/v1/projects", json={"name": "隔离项目"}
        ).json()["id"]
        other_base = "/api/v1/projects/" + other_project
        assert client.post(other_base + "/runs", **args).status_code == 404
        assert client.get(other_base + "/runs/" + key).status_code == 404
        provision_user(path, "read", "复核", "reviewer", "local-test-password")
        outsider.post(
            "/api/v1/auth/login",
            json={"username": "read", "password": "local-test-password"},
        )
        assert outsider.get(uri + "/" + key).status_code == 404
        client.post(base + "/reviewers", json={"username": "read"})
        assert outsider.get(uri + "/" + key).status_code == 200
        assert outsider.post(uri, **args).status_code == 403
