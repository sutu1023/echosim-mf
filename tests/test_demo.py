from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from threading import Barrier

from fastapi.testclient import TestClient

from echosim import demo
from echosim.access import COOKIE, provision_user
from echosim.app import create_app
from echosim.db import connect
from echosim.demo_template import MANIFEST, TEMPLATE, original, portable_content, read_template, validate
from echosim.evidence import FIXTURES


def enter(client, role):
    client.post("/api/v1/auth/demo/visitor").raise_for_status()
    response = client.post("/api/v1/auth/demo", json={"role": role})
    response.raise_for_status()
    return response.json()


def snapshot_counts(path):
    tables = (
        "users",
        "projects",
        "members",
        "documents",
        "artifacts",
        "runs",
        "jobs",
        "events",
        "model_calls",
    )
    with connect(path) as conn:
        return {
            name: conn.execute("SELECT count(*) FROM " + name).fetchone()[0]
            for name in tables
        }


def test_grf_011_012_read_legacy_frozen_graph_without_rewriting_it(tmp_path):
    path = tmp_path / "historic.db"
    with TestClient(create_app(path)) as reader, TestClient(create_app(path)) as outsider:
        project = enter(reader, "reviewer")["project_id"]
        base = "/api/v1/projects/" + project + "/graph"
        first = reader.get(base).json()
        frozen = base + "/" + first["version_id"]
        assert outsider.get(frozen).status_code == 401
        enter(outsider, "analyst")
        assert outsider.get(frozen).status_code == 404
        calls = snapshot_counts(path)["model_calls"]
        with connect(path) as conn:
            params = (first["version_id"],)
            query = "SELECT content FROM artifacts WHERE id=?"
            saved = conn.execute(query, params).fetchone()[0]
            old = json.loads(saved)
            assert all("summary" not in obj for obj in old["nodes"] + old["edges"])
            # An unrelated new version has a term that cannot be found in its cited chunk.
            lone = dict(old["nodes"][0], label="稀有旧称", aliases=[])
            lone.pop("sources")
            newer = {"nodes": [lone], "edges": []}
            conn.execute(
                """INSERT INTO artifacts(id,project_id,kind,scope,status,model,request_id,content)
                   VALUES ('later',?,'graph','','complete','historic','later',?)""",
                (project, json.dumps(newer)),
            )
        latest = reader.get(base).json()
        only = latest["content"]["nodes"][0]
        assert only["summary"] == {
            "text": f"材料图谱将「稀有旧称」归为「{lone['kind']}」。",
            "method": "extractive", "source_ids": [lone["source"]["id"]],
        }
        assert reader.get(frozen).json() == first["content"]
        by_id = {edge["id"]: edge for edge in first["content"]["edges"]}
        for key, page, phrase in [("e1", 1, "周期性断裂"), ("e197", 14, "双刃剑")]:
            edge = by_id[key]
            summary = edge["summary"]
            ref = edge["source"]
            assert summary["method"] == "extractive" and phrase in summary["text"] and "声望悖论" in summary["text"]
            assert summary["source_ids"] == [ref["id"]] and ref["page"] == page
            source_url = f"/api/v1/projects/{project}/evidence/chunks/{ref['id']}"
            assert reader.get(source_url).json()["page"] == page and outsider.get(source_url).status_code == 404
        with connect(path) as conn:
            assert conn.execute(query, params).fetchone()[0] == saved
        assert snapshot_counts(path)["model_calls"] == calls == 0


def test_grf_012_new_template_keeps_only_item_summary_sources():
    import pytest

    sample = read_template()
    graph = sample["graph"]["content"]
    edge = graph["edges"][0]
    body = {"text": "材料提到大学声誉面临的评价。", "method": "model", "source_ids": [edge["source"]["id"]]}
    edge["summary"] = {**body, "private_extra": "ignored"}
    portable = portable_content("graph", graph)
    assert portable["edges"][0]["summary"] == body
    sample["graph"]["content"] = portable
    validate(sample, original())
    node = portable["nodes"][0]
    node["summary"] = {"text": "材料涉及高校声誉。材料讨论媒体议题。材料提供读者反馈。",
                       "method": "model", "source_ids": [node["source"]["id"]]}
    with pytest.raises(ValueError):
        validate(sample, original())
    del node["summary"]
    portable["edges"][0]["summary"]["source_ids"] = [graph["edges"][-1]["source"]["id"]]
    with pytest.raises(ValueError):
        validate(sample, original())


def test_acc_007_008_009_roles_private_recording_and_offline_pdf(tmp_path, monkeypatch):
    for name in ("LLM_MODEL_NAME", "LLM_BASE_URL", "LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "private.db"
    app = create_app(path)
    with TestClient(app) as first, TestClient(app) as second, TestClient(app) as formal:
        assert (
            first.post("/api/v1/auth/demo", json={"role": "analyst"}).status_code == 409
        )
        assert (
            first.post("/api/v1/auth/demo", json={"role": "other"}).status_code == 422
        )
        analyst = enter(first, "analyst")
        reviewer = enter(second, "reviewer")
        base = "/api/v1/projects/" + analyst["project_id"]
        run = base + "/runs/" + analyst["run_id"]
        assert (
            reviewer["project_id"] != analyst["project_id"]
            and reviewer["run_id"] != analyst["run_id"]
        )
        assert [p["id"] for p in first.get("/api/v1/projects").json()] == [
            analyst["project_id"]
        ]
        assert [p["id"] for p in second.get("/api/v1/projects").json()] == [
            reviewer["project_id"]
        ]
        (doc,) = first.get(base + "/documents").json()
        assert doc["page_count"] == 25
        assert (
            sha256(
                first.get(base + "/documents/" + doc["id"] + "/pdf").content
            ).hexdigest()
            == doc["sha256"]
        )
        graph = first.get(base + "/graph").json()["content"]
        assert len(graph["nodes"]) >= 100 and graph["coverage"]["chunks"] == 53
        replay = first.get(run + "/replay").json()
        assert len(replay["environment"]["roles"]) == 50
        events = replay["events"]
        assert [e["ordinal"] for e in events] == list(range(1, 321))
        assert len({e["role_id"] for e in events}) == 50
        assert first.get(run + "/events/" + events[-1]["id"]).json()["round"] == 40
        assert events[-1]["id"].startswith(analyst["run_id"])
        report = first.get(run + "/report").json()
        assert (
            report["content"]["preloaded"] and len(report["content"]["sections"]) == 3
        )
        assert len(report["trace"]) > 0
        for section in report["content"]["sections"]:
            for ref in section["references"]:
                if ref["kind"] == "material":
                    assert (
                        first.get(base + "/evidence/chunks/" + ref["id"]).json()[
                            "document_id"
                        ]
                        == doc["id"]
                    )
                else:
                    assert (
                        first.get(run + "/events/" + ref["id"]).json()["ordinal"]
                        == ref["ordinal"]
                    )
        download = run + "/report/versions/" + report["version_id"] + "/pdf"
        assert all(second.get(url).status_code == 404 for url in (base, run, download))
        assert (
            first.post("/api/v1/projects", json={"name": "额外体验项目"}).status_code
            == 403
        )
        assert (
            first.post(
                base + "/reviewers", json={"username": reviewer["user"]["username"]}
            ).status_code
            == 404
        )
        provision_user(path, "ordinary", "项目分析员", "analyst", "example-password")
        provision_user(
            path, "ordinary-reader", "项目复核员", "reviewer", "example-password"
        )
        formal.post(
            "/api/v1/auth/login",
            json={"username": "ordinary", "password": "example-password"},
        ).raise_for_status()
        own = (
            "/api/v1/projects/"
            + formal.post("/api/v1/projects", json={"name": "正式项目"}).json()["id"]
        )
        assert formal.get(download).status_code == first.get(own).status_code == 404
        assert (
            formal.post(
                own + "/reviewers", json={"username": reviewer["user"]["username"]}
            ).status_code
            == 404
        )
        assert (
            first.post(
                base + "/reviewers", json={"username": "ordinary-reader"}
            ).status_code
            == 404
        )
        old_token = first.cookies.get(COOKIE)
        first.post("/api/v1/auth/logout").raise_for_status()
        assert (
            first.get(
                "/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={old_token}"}
            ).status_code
            == 401
        )
        read = enter(first, "reviewer")
        assert (
            read["project_id"] == analyst["project_id"]
            and read["run_id"] == analyst["run_id"]
        )
        assert read["user"]["id"] != analyst["user"]["id"]
        assert first.get(download).content.startswith(b"%PDF-")
        assert first.post(base + "/graph").status_code == 403
        assert first.post(run + "/resume").status_code == 403
        old_token = first.cookies.get(COOKIE)
        assert enter(first, "analyst") == analyst
        assert (
            first.get(
                "/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={old_token}"}
            ).status_code
            == 401
        )
        assert snapshot_counts(path)["model_calls"] == 0
        with connect(path) as conn:
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()


def test_acc_010_concurrent_initialization_and_interrupted_import(
    tmp_path, monkeypatch
):
    path = tmp_path / "atomic.db"
    app = create_app(path)
    with TestClient(app) as client:
        client.post("/api/v1/auth/demo/visitor").raise_for_status()
        before = snapshot_counts(path)
        broken = tmp_path / "sample"
        broken.mkdir()
        (broken / MANIFEST).write_bytes((FIXTURES / MANIFEST).read_bytes())
        (broken / TEMPLATE).write_bytes(b"damaged")
        app.state.demo_fixtures = broken
        response = client.post("/api/v1/auth/demo", json={"role": "reviewer"})
        assert (
            response.status_code == 503
            and response.json()["detail"]["code"] == "demo_unavailable"
        )
        assert snapshot_counts(path) == before
        del app.state.demo_fixtures
        with monkeypatch.context() as fault:

            def abort(conn, project, analyst, sample):
                assert (
                    conn.execute(
                        "SELECT count(*) FROM members WHERE project_id=?", (project,)
                    ).fetchone()[0]
                    == 2
                )
                raise RuntimeError("unexpected interruption after adding members")

            fault.setattr(demo, "install", abort)
            assert (
                client.post("/api/v1/auth/demo", json={"role": "analyst"}).status_code
                == 503
            )
        assert snapshot_counts(path) == before
        bound = client.cookies.get(demo.VISITOR)
        count = 6
        barrier = Barrier(count)

        def enter_together(i):
            barrier.wait(timeout=10)
            response = client.post(
                "/api/v1/auth/demo",
                headers={"Cookie": f"{demo.VISITOR}={bound}"},
                json={"role": ["analyst", "reviewer"][i % 2]},
            )
            response.raise_for_status()
            return response.json()

        with ThreadPoolExecutor(max_workers=count) as pool:
            results = list(pool.map(enter_together, range(count)))
        assert (
            len({r["project_id"] for r in results})
            == len({r["run_id"] for r in results})
            == 1
        )
        assert len({r["user"]["id"] for r in results}) == 2
        counts = snapshot_counts(path)
        assert counts["users"] == counts["members"] == 2
        assert (
            counts["projects"]
            == counts["documents"]
            == counts["jobs"]
            == counts["runs"]
            == 1
        )
        assert counts["events"] == 320 and counts["model_calls"] == 0


def test_que_006_007_single_active_demo_run_and_resume(tmp_path):
    path = tmp_path / "demo-queue.db"
    app = create_app(path)
    with TestClient(app) as first, TestClient(app) as second:
        a, b = enter(first, "analyst"), enter(second, "analyst")
        base = "/api/v1/projects/" + a["project_id"]
        other = "/api/v1/projects/" + b["project_id"]
        plans = {o["profile"]: o for o in first.get(base + "/environments").json()}
        assert [
            (plans[n]["role_count"], plans[n]["total_steps"]) for n in ("quick", "full")
        ] == [(6, 8), (50, 320)]

        def submit(client, project, env, key):
            return client.post(
                project + "/runs", json={"environment_id": env, "idempotency_key": key}
            )

        quick = submit(first, base, plans["quick"]["id"], "stable")
        quick.raise_for_status()
        assert (
            submit(first, base, plans["quick"]["id"], "stable").json() == quick.json()
        )
        assert (
            submit(first, base, plans["full"]["id"], "stable").json()["detail"]["code"]
            == "idempotency_conflict"
        )
        quick_id = quick.json()["run_id"]
        with connect(path) as conn:
            conn.execute("UPDATE jobs SET status='failed' WHERE run_id=?", (quick_id,))
            conn.execute("UPDATE runs SET status='failed' WHERE id=?", (quick_id,))
        barrier = Barrier(2)

        def new(i):
            barrier.wait(timeout=10)
            return submit(
                first, base, plans[("quick", "full")[i]]["id"], f"distinct-{i}"
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(new, range(2)))
        assert sorted(r.status_code for r in responses) == [202, 409]
        assert (
            next(r for r in responses if r.status_code == 409).json()["detail"]["code"]
            == "demo_run_active"
        )
        assert first.post(base + "/runs/" + quick_id + "/resume").status_code == 409
        other_quick = next(
            item
            for item in second.get(other + "/environments").json()
            if item["profile"] == "quick"
        )
        assert submit(second, other, other_quick["id"], "distinct-0").status_code == 202
        assert submit(first, base, other_quick["id"], "invalid").status_code == 404
        enter(second, "reviewer")
        assert submit(second, other, other_quick["id"], "forbidden").status_code == 403
        assert snapshot_counts(path)["runs"] == snapshot_counts(path)["jobs"] == 5
