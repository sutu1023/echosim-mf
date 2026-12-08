"""ACC-011/012: browser-origin grants and the normal project authorization boundary."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import secrets
import time

from fastapi.testclient import TestClient

from echosim.access import COOKIE, provision_user, token_hash
from echosim.app import create_app
from echosim.db import connect

SITE = "http://localhost:4173"
API = "http://127.0.0.1:8097"
ROOT = SITE + "/echosim-mf/"
AUTH = "/api/v1/auth/workspace"


def transaction():
    verifier = secrets.token_urlsafe(32)
    state = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return ({"redirect_uri": ROOT, "state": state, "code_challenge": challenge, "code_challenge_method": "S256"},
            {"redirect_uri": ROOT, "state": state, "code_verifier": verifier})


def test_grant_origin_lifetime_atomicity_and_existing_authorization(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ECHOSIM_PAGES_URL", ROOT)
    monkeypatch.setenv("ECHOSIM_PUBLIC_ORIGIN", API)
    path = tmp_path / "auth.sqlite"
    app = create_app(path)
    with TestClient(app, base_url=API) as ip, TestClient(app, base_url=API) as tab:
        assert ip.get(AUTH + "/config").json() == {"redirect_uri": ROOT}
        provision_user(path, "review", "复核", "reviewer", "local-review-password")
        user = ip.post("/api/v1/auth/login", json={"username": "review", "password": "local-review-password"}).json()
        auth, exchange = transaction()
        assert ip.post(AUTH + "/authorize", headers={"origin": SITE}, json=auth).status_code == 403
        assert ip.post(AUTH + "/authorize", headers={"origin": API}, json={**auth, "redirect_uri": SITE+"/other/"}).status_code == 403
        assert ip.post(AUTH + "/authorize", headers={"origin": API}, json={**auth, "expected_user_id": "other"}).status_code == 409

        def grant():
            result = ip.post(AUTH + "/authorize", headers={"origin": API}, json=auth)
            assert result.status_code == 200
            assert result.json()["state"] == auth["state"]
            return {**exchange, "code": result.json()["code"]}

        def redeem(body, origin=SITE):
            return tab.post(AUTH + "/token", headers={"origin": origin}, json=body)

        expired = grant()
        with connect(path) as db:
            db.execute("UPDATE workspace_codes SET expires_at=0")
        assert redeem(expired).status_code == 400
        body = grant()
        assert redeem(body, "https://elsewhere.invalid").status_code == 403
        assert redeem({**body, "code_verifier": secrets.token_urlsafe(32)}).status_code == 400
        assert redeem({**body, "state": secrets.token_urlsafe(32)}).status_code == 400
        assert redeem({**body, "redirect_uri": ROOT + "other"}).status_code == 403
        with connect(path) as db:
            db.execute("UPDATE sessions SET expires_at=?", (int(time.time()) + 45,))
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(redeem, [body]*4))
        assert sorted(r.status_code for r in replies) == [200, 400, 400, 400]
        good = next(r for r in replies if r.status_code == 200)
        assert good.headers["access-control-allow-origin"] == SITE
        assert "access-control-allow-credentials" not in good.headers
        token = good.json()["access_token"]
        assert 0 < good.json()["expires_in"] <= 45
        headers = {"origin": SITE, "authorization": "Bearer " + token}
        assert tab.get("/api/v1/auth/me", headers=headers).json()["id"] == user["id"]
        assert tab.get("/api/v1/auth/me", headers={"authorization": "Bearer " + token}).status_code == 401
        assert ip.get("/api/v1/auth/me", headers={"origin": SITE}).status_code == 401
        assert tab.post("/api/v1/projects", headers=headers, json={"name": "只读"}).status_code == 403
        assert tab.get("/api/v1/projects/other", headers=headers).status_code == 404
        assert tab.get("/api/v1/projects/other/documents/other/pdf", headers=headers).status_code == 404
        assert tab.get("/api/v1/projects/other/runs/other/report/versions/other/pdf", headers=headers).status_code == 404
        preflight = tab.options("/api/v1/projects", headers={
            "Origin": SITE, "Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "authorization,content-type",
        })
        assert preflight.status_code == 200 and preflight.headers["access-control-allow-origin"] == SITE
        with connect(path) as db:
            assert db.execute("SELECT token_hash FROM workspace_tokens").fetchone()[0] == token_hash(token)
        assert tab.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert tab.get("/api/v1/auth/me", headers=headers).status_code == 401
        assert ip.get("/api/v1/auth/me").status_code == 401
        assert COOKIE not in tab.cookies
        logs = capsys.readouterr().out
        assert all(value not in logs for value in (body["code"], body["code_verifier"], token))


def test_expired_tab_and_revoked_parent_cannot_read(tmp_path, monkeypatch):
    monkeypatch.setenv("ECHOSIM_PAGES_URL", ROOT)
    monkeypatch.setenv("ECHOSIM_PUBLIC_ORIGIN", API)
    path = tmp_path / "tab.sqlite"
    with TestClient(create_app(path), base_url=API) as client:
        provision_user(path, "a", "分析", "analyst", "local-analyst-password")
        client.post("/api/v1/auth/login", json={"username": "a", "password": "local-analyst-password"})
        def issue():
            args, key = transaction()
            code = client.post(AUTH+"/authorize", json=args, headers={"origin": API}).json()["code"]
            token = client.post(AUTH+"/token", json={**key, "code": code}, headers={"origin": SITE}).json()["access_token"]
            return {"origin": SITE, "authorization": "Bearer "+token}
        expired, active = issue(), issue()
        with connect(path) as db:
            db.execute("UPDATE workspace_tokens SET expires_at=0 WHERE token_hash=?", (token_hash(expired["authorization"][7:]),))
        assert client.get("/api/v1/projects", headers=expired).status_code == 401
        assert client.post("/api/v1/projects", headers=active, json={"name":"可写项目"}).status_code == 201
        assert client.post("/api/v1/auth/logout").status_code == 204
        assert client.get("/api/v1/projects", headers=active).status_code == 401
