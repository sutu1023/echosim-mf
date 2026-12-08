"""Temporary API/worker processes and a counting loopback Chat Completions server."""
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx


def api_port():
    with closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@dataclass
class Behaviour:
    mode: str = "ok"
    usage: int | None = 41
    arrived: threading.Event = field(default_factory=threading.Event)
    release: threading.Event = field(default_factory=threading.Event)


class Provider(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), ProviderHandler)
        self.queue = []
        self.receipts = []
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    def schedule(self, mode="ok", usage=41):
        current = Behaviour(mode, usage)
        with self.lock:
            self.queue.append(current)
        return current

    def handle_error(self, request, client_address):
        # A timed-out or deliberately stopped worker can disconnect before its reply arrives.
        if not isinstance(sys.exception(), (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)

    def close(self):
        self.shutdown()
        self.thread.join()
        self.server_close()


class ProviderHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        wire = self.rfile.read(int(self.headers["content-length"])).decode("utf-8")
        body = json.loads(wire)
        start = re.search(r'"messages"\s*:\s*', wire).end()
        _, size = json.JSONDecoder().raw_decode(wire[start:])
        message_bytes = len(wire[start:start + size].encode("utf-8"))
        data = json.loads(body["messages"][-1]["content"])
        with self.server.lock:
            selected = self.server.queue.pop(0) if self.server.queue else Behaviour()
            index = len(self.server.receipts) + 1
            self.server.receipts.append({"index": index, "max_tokens": body["max_tokens"],
                                         "reservation": message_bytes + body["max_tokens"],
                                         "purpose": "decision" if "platform" in data else "generation",
                                         "usage": selected.usage, "mode": selected.mode})
        selected.arrived.set()
        if selected.mode == "block":
            selected.release.wait(15)
        if selected.mode == "timeout":
            time.sleep(5)
        if "role_id" in data and "platform" in data:
            result = {"role_id": data["role_id"], "platform": data["platform"],
                      "action": data["allowed_actions"][0], "text": "本地独立验收的一项决策。", "parent": None}
        elif "sources" in data:
            source = next(iter(data["sources"]))
            result = {"nodes": [{"id": "n1", "label": "学院", "kind": "机构", "source": source,
                                "summary": {"text": "材料提到学院开展活动。", "source_ids": [source]}}], "edges": []}
        else:
            ref = data.get("own_actions") or [row["ref"] for row in data.get("simulation", [])]
            result = ({"supported": True, "text": "推演发言讨论了材料涉及的事项。", "refs": ref[:1]}
                      if ref else {"supported": False})
        if selected.mode == "bad_action":
            result["action"] = "invalid"
        envelope = {
            "id": f"local-provider-{index}", "choices": [{"finish_reason": "stop", "message": {
                "content": "{" if selected.mode == "invalid" else json.dumps(result, ensure_ascii=False)}}],
        }
        if selected.mode == "truncated":
            envelope["choices"][0]["finish_reason"] = "length"
        if selected.mode == "no_choice":
            envelope["choices"] = []
        if selected.usage is not None:
            envelope["usage"] = {"total_tokens": selected.usage}
        encoded = json.dumps(envelope).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


class Service:
    def __init__(self, tree, tmp, provider, port):
        self.tree, self.tmp, self.db = Path(tree).resolve(), Path(tmp).resolve(), Path(tmp).resolve() / "review.sqlite"
        self.port = port
        self.origin = f"http://127.0.0.1:{port}"
        self.pages = "http://localhost:4173"
        self.env = {**os.environ, "PYTHONPATH": str(self.tree / "backend"),
                    "ECHOSIM_DB_PATH": str(self.db), "ECHOSIM_PUBLIC_ORIGIN": self.origin,
                    "ECHOSIM_PAGES_URL": self.pages + "/echosim-mf/", "LLM_TIMEOUT_SECONDS": "4",
                    "ECHOSIM_LEASE_SECONDS": "0.6", "LLM_API_KEY": secrets.token_urlsafe(12),
                    "LLM_MODEL_NAME": "independent-fixture", "NO_PROXY": "localhost,127.0.0.1",
                    "LLM_BASE_URL": f"http://127.0.0.1:{provider.server_port}/v1"}
        if sys.platform == "darwin" and shutil.which("brew"):
            prefix = subprocess.check_output(["brew", "--prefix"], text=True).strip()
            self.env["DYLD_FALLBACK_LIBRARY_PATH"] = prefix + "/lib"
        self.api = None

    def client(self):
        return httpx.Client(base_url=self.origin, timeout=30, trust_env=False)

    def start(self, module, args=(), **options):
        with (self.tmp / (module + ".log")).open("ab") as log:
            return subprocess.Popen([sys.executable, "-m", module, *args], cwd=self.tree,
                                    env=self.env, stdout=log, stderr=log, **options)

    @contextmanager
    def serve(self):
        self.api = self.start("uvicorn", ["echosim.app:app", "--host", "127.0.0.1", "--port", str(self.port),
                                         "--no-access-log"])
        try:
            with self.client() as probe:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    if self.api.poll() is not None:
                        raise AssertionError((self.tmp / "uvicorn.log").read_text()[-3000:])
                    try:
                        if probe.get("/health").json().get("database") == "ok":
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(.06)
                else:
                    raise AssertionError("local API failed to become healthy")
            yield
        finally:
            self.api.terminate()
            try:
                self.api.wait(5)
            except subprocess.TimeoutExpired:
                self.api.kill()
                self.api.wait()

    def worker(self, wait=True):
        proc = self.start("echosim.worker", ["--once"])
        if wait:
            assert proc.wait(timeout=15) == 0, (self.tmp / "echosim.worker.log").read_text()[-800:]
        return proc

    def sql(self, query, args=()):
        with closing(sqlite3.connect(self.db)) as db, db:
            return db.execute(query, args).fetchall()


def enter(client, role="analyst"):
    client.post("/api/v1/auth/demo/visitor").raise_for_status()
    login = client.post("/api/v1/auth/demo", json={"role": role})
    login.raise_for_status()
    data = login.json()
    return "/api/v1/projects/" + data["project_id"], data["run_id"]


def launch(client, base, key):
    plans = client.get(base + "/environments").json()
    env_id = next(plan["id"] for plan in plans if plan["profile"] == "quick")
    return client.post(base + "/runs", json={"environment_id": env_id, "idempotency_key": key})


def pages_client(service, source):
    client = service.client()
    redirect = service.pages + "/echosim-mf/"
    verifier, state = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    auth = {"redirect_uri": redirect, "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    grant = source.post("/api/v1/auth/workspace/authorize", headers={"origin": service.origin}, json=auth)
    grant.raise_for_status()
    redeemed = client.post("/api/v1/auth/workspace/token", headers={"origin": service.pages},
                           json={"redirect_uri": redirect, "state": state, "code": grant.json()["code"],
                                 "code_verifier": verifier})
    redeemed.raise_for_status()
    client.headers.update({"Origin": service.pages, "Authorization": "Bearer " + redeemed.json()["access_token"]})
    return client


def feedback(client, base, template):
    return client.post(f"{base}/runs/{template}/dialogue",
                       json={"kind": "report", "question": "原始材料如何说明学校声誉变化？"})


def seed_legacy(service, provider, client):
    with service.serve():
        base, sample = enter(client)
        run = launch(client, base, "legacy-run")
        run.raise_for_status()
        rid = run.json()["run_id"]
        provider.schedule(usage=83)
        service.worker()
        assert client.get(f"{base}/runs/{rid}").json()["completed_steps"] == 1
        assert service.sql("SELECT tokens FROM model_calls") == [(83,)]
    return base, sample, rid
