"""Loopback black-box acceptance. Use the application venv's Python in an independent checkout."""
import argparse
import errno
import secrets
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from loopback import (
    Provider,
    Service,
    api_port,
    enter,
    feedback,
    launch,
    pages_client,
    seed_legacy,
)

INITIAL = {"limit": 800_000, "used": 0, "reserved": 0, "remaining": 800_000}
DENIED = "demo_token_quota_exceeded"


def quota(client, project):
    reply = client.get(project)
    reply.raise_for_status()
    value = reply.json()["demo_token_quota"]
    assert set(value) == set(INITIAL) and all(type(n) is int and n >= 0 for n in value.values()), value
    assert value["remaining"] == max(0, value["limit"] - value["used"] - value["reserved"]), value
    return value


def denied(response):
    assert response.status_code == 429, (response.status_code, response.text[:250])
    assert response.json()["detail"]["code"] == DENIED, response.text[:250]


def snapshot(client, project, run):
    item = client.get(f"{project}/runs/{run}")
    item.raise_for_status()
    return item.json()


def budget_and_concurrency(service, provider, analyst, project, run, historic):
    run_url = f"{project}/runs/{historic}"
    assert quota(analyst, project) == INITIAL
    print("ACC-013 old project receives full initial balance")
    assert service.sql("SELECT tokens FROM model_calls") == [(83,)]
    old_events = analyst.get(run_url + "/events").json()
    first = provider.schedule(usage=37)
    first_reply = feedback(analyst, project, run)
    assert first_reply.status_code == 201 and first.arrived.is_set(), first_reply.text[:300]
    expected_hold = provider.receipts[-1]["reservation"]
    with closing(pages_client(service, analyst)) as pages:
        assert quota(analyst, project) == quota(pages, project) and quota(pages, project)["used"] == 37
    assert enter(analyst, "reviewer")[0] == project
    assert quota(analyst, project)["used"] == 37
    assert launch(analyst, project, "reviewer").status_code == 403
    assert enter(analyst)[0] == project
    provider.schedule(usage=43)
    service.worker()
    assert quota(analyst, project)["used"] == 80
    prefix = analyst.get(run_url + "/events").json()
    assert len(prefix) == 2 and prefix[0] == old_events[0]
    print("ACC-013 cookie, analyst/reviewer, PKCE and upgraded worker share a single debit history")

    provider.schedule(usage=quota(analyst, project)["remaining"] - expected_hold)
    assert feedback(analyst, project, run).status_code == 201
    assert quota(analyst, project)["remaining"] == expected_hold
    pending = provider.schedule(mode="block", usage=expected_hold - 1)
    count = len(provider.receipts)
    with ThreadPoolExecutor(max_workers=1) as pool, closing(pages_client(service, analyst)) as pages:
        future = pool.submit(feedback, pages, project, run)
        try:
            assert pending.arrived.wait(10), "model did not receive the held request"
            assert provider.receipts[-1]["reservation"] == expected_hold
            q = quota(analyst, project)
            assert q["reserved"] == expected_hold and q["remaining"] == 0, q
            service.worker()
            failed = snapshot(analyst, project, historic)
            assert (failed["status"], failed["error_code"], failed["completed_steps"]) == ("failed", DENIED, 2), failed
            assert analyst.get(run_url + "/events").json() == prefix
            assert len(provider.receipts) == count + 1
            assert launch(analyst, project, "legacy-run").json()["run_id"] == historic
            full_env = next(e["id"] for e in analyst.get(project + "/environments").json() if e["profile"] == "full")
            conflict = analyst.post(project + "/runs", json={"environment_id": full_env, "idempotency_key": "legacy-run"})
            assert conflict.status_code == 409 and conflict.json()["detail"]["code"] == "idempotency_conflict"
            denied(launch(analyst, project, "no-budget"))
            denied(analyst.post(run_url + "/resume"))
        finally:
            pending.release.set()
        assert future.result(timeout=6).status_code == 201
    assert quota(analyst, project)["remaining"] == 1
    assert analyst.post(run_url + "/resume").status_code == 202
    service.worker()
    assert snapshot(analyst, project, historic)["error_code"] == DENIED
    assert analyst.get(run_url + "/events").json() == prefix and len(provider.receipts) == count + 1
    other = launch(analyst, project, "positive-low")
    assert other.status_code == 202
    service.worker()
    assert snapshot(analyst, project, other.json()["run_id"])["error_code"] == DENIED
    print(f"ACC-015/QUE-006/008 恰好预留 {expected_hold}，只有一笔外呼。零余额、余额 1 与检查点恢复通过。")


def simultaneous(service, provider):
    with service.client() as owner:
        project, rid = enter(owner)
        assert feedback(owner, project, rid).status_code == 201
        unit = provider.receipts[-1]["reservation"]
        q = quota(owner, project)
        provider.schedule(usage=q["remaining"] - unit)
        assert feedback(owner, project, rid).status_code == 201
        assert quota(owner, project)["remaining"] == unit
        pending = provider.schedule(mode="block", usage=unit)
        count = len(provider.receipts)
        ready = threading.Barrier(3)

        def compete():
            with service.client() as client:
                client.cookies.update(owner.cookies)
                ready.wait(timeout=3)
                return feedback(client, project, rid)

        with ThreadPoolExecutor(max_workers=3) as pool:
            requests = [pool.submit(compete) for _ in range(3)]
            try:
                assert pending.arrived.wait(10)
                deadline = time.monotonic() + 2.5
                while sum(f.done() for f in requests) < 2 and time.monotonic() < deadline:
                    time.sleep(.015)
            finally:
                pending.release.set()
            answers = [f.result() for f in requests]
        assert sorted(r.status_code for r in answers) == [201, 429, 429], [(r.status_code, r.text[:80]) for r in answers]
        for answer in answers:
            if answer.status_code == 429:
                denied(answer)
        assert len(provider.receipts) == count + 1 and quota(owner, project)["remaining"] == 0
        print(f"ACC-015 三个客户端同时请求，余额 {unit}，供应商收到一笔，HTTP 返回 201、429、429。")


def checks_exhausted(service, provider):
    with service.client() as visitor, service.client() as second, service.client() as anonymous:
        project, sample = enter(visitor)
        other, _ = enter(second)
        run_url = f"{project}/runs/{sample}"
        assert quota(second, other) == quota(visitor, project) == INITIAL
        names = [role["id"] for role in visitor.get(run_url + "/dialogue").json()["roles"][:2]]
        assert len(names) == 2
        partial = {"kind": "survey", "question": "材料如何涉及学校声誉？", "role_ids": names}
        provider.schedule(usage=800_111)
        count = len(provider.receipts)
        response = visitor.post(run_url + "/dialogue", json=partial)
        assert response.status_code == 201, response.text[:300]
        answers = response.json()["answers"]
        assert [a["status"] for a in answers] == ["answered", "failed"], answers
        assert answers[0]["references"] and answers[1]["error_code"] == DENIED
        assert visitor.get(run_url + "/dialogue/" + response.json()["id"]).json()["answers"] == answers
        assert len(provider.receipts) == count + 1
        assert quota(visitor, project)["used"] == 800111 and quota(visitor, project)["remaining"] == 0
        denied(visitor.post(run_url + "/dialogue", json=partial))
        denied(feedback(visitor, project, sample))
        denied(visitor.post(run_url + "/dialogue", json={**partial, "kind": "interview", "role_ids": names[:1]}))
        q_before = quota(visitor, project)
        latest_env = visitor.get(project + "/environments").json()[0]
        free = visitor.post(project + "/environments", json={"profile": latest_env["profile"]})
        assert free.status_code == 201, free.text[:300]
        denied(visitor.post(project + "/environments", json={"profile": "quick" if latest_env["profile"] == "full" else "full"}))
        for uri in (project + "/graph", run_url + "/report"):
            denied(visitor.post(uri))
        assert anonymous.get(project).status_code == 401
        assert second.get(project).status_code == 404
        assert quota(second, other) == INITIAL
        assert enter(visitor, "reviewer") == (project, sample)
        assert visitor.post(project + "/graph").status_code == 403
        assert visitor.get(project + "/graph").json()["version_id"]
        replay = visitor.get(run_url + "/replay")
        assert replay.status_code == 200 and len(replay.json()["events"]) == 320
        report = visitor.get(run_url + "/report").json()
        pdf = visitor.get(run_url + "/report/versions/" + report["version_id"] + "/pdf")
        assert pdf.content.startswith(b"%PDF-"), (pdf.status_code, pdf.text[:40])
        assert quota(visitor, project) == q_before and len(provider.receipts) == count + 1
        print("ACC-014/017 actual 800111 charged, two-role survey persisted first cited answer, denied 429s, free replay/PDF/roster reuse and role isolation")


def formal(service, provider):
    password = secrets.token_urlsafe(23)
    subprocess.run([sys.executable, "-m", "echosim.manage", "create-user", "--username", "ordinary-acceptance",
                    "--display-name", "正式验收", "--role", "analyst", "--password-stdin"],
                   env=service.env, cwd=service.tree, input=password+"\n", text=True, capture_output=True, check=True)
    with service.client() as visitor:
        visitor.post("/api/v1/auth/login", json={"username": "ordinary-acceptance", "password": password}).raise_for_status()
        record = visitor.post("/api/v1/projects", json={"name":"正式额度对照"}).json()
        prefix = "/api/v1/projects/" + record["id"]
        assert "demo_token_quota" not in visitor.get(prefix).json()
        imported = visitor.post(prefix + "/documents/case")
        imported.raise_for_status()
        count = len(provider.receipts)
        graph = visitor.post(prefix + "/graph")
        assert graph.status_code == 200, graph.text[:190]
        assert len(provider.receipts) - count == 53
        print("ACC-014 正式项目登录并导入原件，构图发出 53 笔外呼。正式项目详情省略体验额度。")


def uncertain(service, provider, visitor, project, rid):
    prev = quota(visitor, project)
    provider.schedule(usage=None)
    assert feedback(visitor, project, rid).status_code == 201
    q = quota(visitor, project)
    assert q["used"] - prev["used"] == provider.receipts[-1]["reservation"] and q["reserved"] == 0
    provider.schedule(usage=-3)
    assert feedback(visitor, project, rid).status_code == 201
    invalid_usage = quota(visitor, project)
    assert invalid_usage["used"] - q["used"] == provider.receipts[-1]["reservation"]
    provider.schedule(mode="no_choice", usage=31)
    bad_envelope = feedback(visitor, project, rid)
    assert bad_envelope.status_code == 201 and bad_envelope.json()["answers"][0]["status"] == "failed"
    q = quota(visitor, project)
    assert q["used"] - invalid_usage["used"] == 31
    provider.schedule(mode="timeout")
    count = len(provider.receipts)
    reply = feedback(visitor, project, rid)
    assert reply.status_code == 201 and reply.json()["answers"][0]["status"] == "failed", reply.text[:200]
    nxt = quota(visitor, project)
    assert len(provider.receipts) == count + 1 and nxt["used"] - q["used"] == provider.receipts[-1]["reservation"]
    print("ACC-016 missing usage and HTTP read timeout consume the request-byte reservation")
    plain = Service(service.tree, service.tmp, provider, api_port())
    plain.env.pop("LLM_API_KEY")
    with plain.serve(), plain.client() as second:
        second.cookies.update(visitor.cookies)
        before = len(provider.receipts)
        rejected = feedback(second, project, rid)
        assert rejected.status_code == 201 and rejected.json()["answers"][0]["error_code"] == "model_unconfigured"
        assert quota(second, project) == quota(visitor, project) == nxt and len(provider.receipts) == before
    print("ACC-016 unconfigured process produces no outgoing request or charge")
    refused = Service(service.tree, service.tmp, provider, api_port())
    unused = api_port()
    assert unused != refused.port
    with closing(socket.socket()) as nowhere:
        nowhere.settimeout(.5)
        assert nowhere.connect_ex(("127.0.0.1", unused)) == errno.ECONNREFUSED
    refused.env["LLM_BASE_URL"] = f"http://127.0.0.1:{unused}/v1"
    with refused.serve(), refused.client() as second:
        second.cookies.update(visitor.cookies)
        before = len(provider.receipts)
        rejected = feedback(second, project, rid)
        assert rejected.status_code == 201 and rejected.json()["answers"][0]["error_code"] == "model_unavailable"
        assert quota(second, project) == quota(visitor, project) == nxt and len(provider.receipts) == before
    print("ACC-016 TCP 拒连归还预留。供应商收包后读超时按预留结算。")
    launch_resp = launch(visitor, project, "faulty-retry")
    launch_resp.raise_for_status()
    live = launch_resp.json()["run_id"]
    provider.schedule(mode="truncated", usage=11)
    provider.schedule(mode="invalid", usage=19)
    provider.schedule(usage=23)
    count = len(provider.receipts)
    service.worker()
    assert snapshot(visitor, project, live)["completed_steps"] == 1
    assert len(provider.receipts) == count + 3 and quota(visitor, project)["used"] == nxt["used"] + 53
    assert provider.receipts[-1]["reservation"] > provider.receipts[-3]["reservation"]
    print("ACC-015/016 output limit, invalid JSON, valid retry: one event, three outgoing attempts, 11+19+23 charged")
    time.sleep(.8)
    provider.schedule(mode="bad_action", usage=17)
    service.worker()
    current = snapshot(visitor, project, live)
    assert current["status"] == "failed" and current["completed_steps"] == 1
    assert quota(visitor, project)["used"] == nxt["used"] + 70
    assert visitor.post(f"{project}/runs/{live}/resume").status_code == 202
    print("ACC-015 业务校验失败的回执仍扣 17，重试保留已提交检查点。")
    return live


def crash(service, provider, client, project, live):
    before = quota(client, project)
    checkpoint = snapshot(client, project, live)["completed_steps"]
    # Start a separate worker after the previous one-shot worker's short job lease ends.
    time.sleep(.8)
    stuck = provider.schedule(mode="block", usage=123)
    proc = service.worker(wait=False)
    peer = Service(service.tree, service.tmp, provider, api_port())
    try:
        assert stuck.arrived.wait(8)
        reservation = provider.receipts[-1]["reservation"]
        assert quota(client, project)["reserved"] == reservation
        with peer.serve(), peer.client() as other:
            other.cookies.update(client.cookies)
            live_quota = quota(other, project)
            assert live_quota["used"] == before["used"] and live_quota["reserved"] == reservation
            proc.kill()
            proc.wait(5)
            stuck.release.set()
            observed = quota(other, project)
            assert observed["used"] + observed["reserved"] == before["used"] + reservation, observed
        with peer.serve(), peer.client() as other:
            other.cookies.update(client.cookies)
            start = time.monotonic()
            while time.monotonic() - start < 100:
                final = quota(other, project)
                if final["reserved"] == 0:
                    break
                time.sleep(.5)
            assert final["reserved"] == 0 and final["used"] == before["used"] + reservation, final
            assert snapshot(other, project, live)["completed_steps"] == checkpoint
        with peer.serve(), peer.client() as other:
            other.cookies.update(client.cookies)
            assert quota(other, project) == final
        print(f"ACC-016 genuine worker SIGKILL after HTTP receipt: live reservation respected across startup, reclaimed {reservation} once, saved prefix unchanged")
    finally:
        stuck.release.set()
        if proc.poll() is None:
            proc.kill()
            proc.wait(5)


def full_case(service, provider, client):
    project, _ = enter(client)
    envs = client.get(project + "/environments").json()
    full = next(plan for plan in envs if plan["profile"] == "full")
    response = client.post(project + "/runs", json={"environment_id": full["id"], "idempotency_key": "full"})
    response.raise_for_status()
    path = project + "/runs/" + response.json()["run_id"]
    before = len(provider.receipts)
    for _ in range(320):
        provider.schedule(usage=2100)
    worker = service.start("echosim.worker")
    try:
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            state = client.get(path).json()
            if state["status"] in ("failed", "completed"):
                break
            time.sleep(.25)
        events = client.get(path + "/events").json()
        assert state["status"] == "completed" and [e["ordinal"] for e in events] == list(range(1, 321))
        assert len(provider.receipts) - before == 320
        assert quota(client, project) == {"limit": 800000, "used": 672000, "remaining": 128000, "reserved": 0}
        print("QUE-008 complete worker simulation, 320 fixed receipts, 672000 billed and 128000 left")
    finally:
        worker.terminate()
        worker.wait(10)


def run(args):
    provider = Provider()
    try:
        with TemporaryDirectory(prefix="demo-token-review-", delete=not args.keep) as tmp:
            if args.keep:
                print("isolated evidence directory", tmp, flush=True)
            port = api_port()
            previous = Service(args.old, tmp, provider, port)
            current = Service(args.candidate, tmp, provider, port)
            with current.client() as original:
                base, run, historic = seed_legacy(previous, provider, original)
                with current.serve():
                    budget_and_concurrency(current, provider, original, base, run, historic)
                with previous.serve():
                    assert len(original.get(f"{base}/runs/{historic}/events").json()) == 2
                with current.serve():
                    assert quota(original, base)["remaining"] == 1
                    simultaneous(current, provider)
                    checks_exhausted(current, provider)
                    formal(current, provider)
                    with current.client() as fresh:
                        full_case(current, provider, fresh)
                    with current.client() as probe:
                        project, template = enter(probe)
                        live = uncertain(current, provider, probe, project, template)
                        crash(current, provider, probe, project, live)
            print("independent loopback HTTP receipt count", len(provider.receipts))
    finally:
        provider.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--candidate", type=Path, default=Path.cwd())
    p.add_argument("--keep", action="store_true")
    run(p.parse_args())
