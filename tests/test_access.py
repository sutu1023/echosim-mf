import pytest
from fastapi.testclient import TestClient

from echosim.access import COOKIE, provision_user
from echosim.app import create_app
from echosim.db import connect

API = "/api/v1"


@pytest.fixture
def accounts(tmp_path):
    path = tmp_path / "case.sqlite"
    app = create_app(path)
    with TestClient(app) as owner, TestClient(app) as reviewer, TestClient(app) as outsider:
        for username, role in [("a", "analyst"), ("b", "reviewer"), ("c", "analyst")]:
            provision_user(path, username, username.upper(), role, "local-test-password")
        for username, client in zip(("a", "b", "c"), (owner, reviewer, outsider)):
            response = client.post(API + "/auth/login", json={"username": username, "password": "local-test-password"})
            assert response.status_code == 200
            assert "httponly" in response.headers["set-cookie"].lower()
        yield path, owner, reviewer, outsider


def test_project_creation_visibility_and_permissions(accounts):
    path, owner, reviewer, outsider = accounts
    project = owner.post(API + "/projects", json={"name": "武大案例"}).json()
    endpoint = API + "/projects/" + project["id"]
    assert owner.get(endpoint).json()["name"] == "武大案例"  # ACC-001
    assert owner.get(API + "/projects").json()[0]["id"] == project["id"]
    assert owner.patch(endpoint, json={"name": "复核中的项目"}).status_code == 200
    assert reviewer.get(API + "/projects").json() == []
    assert owner.post(endpoint + "/reviewers", json={"username":"b"}).status_code == 201
    assert reviewer.get(endpoint).json()["role"] == "reviewer"  # ACC-002
    forbidden = reviewer.patch(endpoint, json={"name":"越界更新"})
    assert forbidden.status_code == 403  # ACC-004
    assert reviewer.post(API + "/projects", json={"name": "不可创建"}).status_code == 403
    assert owner.get(endpoint).json()["name"] == "复核中的项目"

    assert outsider.get(API + "/projects").json() == []  # ACC-005
    missing = outsider.get(API + "/projects/does-not-exist")
    for response in [outsider.get(endpoint), outsider.patch(endpoint, json={"name":"越权"})]:
        assert response.status_code == missing.status_code == 404
        assert response.json() == missing.json()
        with connect(path) as conn:
            row = conn.execute("SELECT * FROM audit_events WHERE request_id=?", (response.headers["x-request-id"],)).fetchone()
            assert row["project_id"] == project["id"] and row["result"] == "not_found"


def test_authentication_lifecycle_and_redaction(accounts, capsys):
    path, owner, _, __ = accounts
    token = owner.cookies[COOKIE]
    assert owner.post(API + "/auth/logout").status_code == 204
    assert owner.get(API + "/auth/me").status_code == 401
    assert owner.get(API + "/projects", headers={"cookie": f"{COOKIE}={token}"}).status_code == 401  # ACC-003
    bad_password = "incorrect-test-value"
    response = owner.post(API + "/auth/login", json={"username":"a", "password":bad_password})
    assert response.status_code == 401 and "set-cookie" not in response.headers  # ACC-006
    assert owner.get(API + "/projects").status_code == 401
    logs = capsys.readouterr().out
    assert token not in logs and bad_password not in logs and bad_password not in response.text
    with connect(path) as conn:
        assert "local-test-password" not in conn.execute("SELECT password_hash FROM users LIMIT 1").fetchone()[0]
        assert conn.execute("SELECT count(*) FROM sessions WHERE token_hash=?", (token,)).fetchone()[0] == 0


def test_browser_write_origin_and_validation_secrets(accounts):
    _, owner, _, _ = accounts
    response = owner.post(API + "/projects", headers={"origin": "https://unrelated.invalid"}, json={"name": "未授权来源"})
    assert response.status_code == 403
    assert owner.get(API + "/projects").json() == []
    password = "p" * 140
    response = owner.post(API + "/auth/login", json={"username": "unknown", "password": password})
    assert response.status_code == 422 and password not in response.text
    old_cookie = owner.cookies[COOKIE]
    assert owner.post(API + "/auth/login", json={"username":"a", "password":"wrong"}).status_code == 401
    assert owner.get(API + "/projects", headers={"cookie": f"{COOKIE}={old_cookie}"}).status_code == 401
