import json

import pytest
from fastapi.testclient import TestClient

from echosim.app import create_app
from echosim.db import connect


def test_health_and_restart_persistence(tmp_path):
    path = tmp_path / "nested" / "app.sqlite"
    with TestClient(create_app(path)) as client:
        assert client.get("/health").json()["database"] == "ok"  # BOOT-001
        with connect(path) as conn:
            conn.execute("INSERT INTO runtime_meta VALUES ('marker', 'survives')")
    with TestClient(create_app(path)) as client:
        assert client.get("/health").status_code == 200
        with connect(path) as conn:
            assert conn.execute("SELECT value FROM runtime_meta WHERE name='marker'").fetchone()[0] == "survives"  # BOOT-002


def test_request_id_links_json_log(tmp_path, capsys):
    with TestClient(create_app(tmp_path / "app.sqlite")) as client:
        response = client.get("/health")
        request_id = response.headers["x-request-id"]  # BOOT-003
        records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert any(record.get("request_id") == request_id and record["path"] == "/health"
                   and record["status"] == 200 and record["duration_ms"] >= 0 for record in records)


def test_broken_database_is_unhealthy(tmp_path):
    path = tmp_path / "app.sqlite"
    with TestClient(create_app(path)) as client:
        with connect(path) as conn:
            conn.execute("DROP TABLE runtime_meta")
        assert client.get("/health").status_code == 503  # BOOT-004


@pytest.mark.parametrize(
    ("damage", "repair", "reason"),
    [
        ("ALTER TABLE runtime_meta RENAME TO isolated_meta",
         "ALTER TABLE isolated_meta RENAME TO runtime_meta", "missing_schema_table"),
        ("ALTER TABLE runtime_meta RENAME COLUMN value TO isolated_value",
         "ALTER TABLE runtime_meta RENAME COLUMN isolated_value TO value", "missing_schema_column"),
    ],
)
def test_health_fault_is_diagnosable_and_recovers(tmp_path, capsys, damage, repair, reason):
    """BOOT-004: report an identifiable, sanitized server cause tied to the failing request."""
    path = tmp_path / "app.sqlite"
    with TestClient(create_app(path)) as client:
        with connect(path) as conn:
            conn.execute(damage)
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json() == {"service": "echosim-mf", "status": "unavailable", "database": "unavailable"}

        request_id = response.headers["x-request-id"]
        records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        failure, = [r for r in records if r["operation"] == "database_health_failed"]
        assert failure["request_id"] == request_id
        assert failure["reason"] == reason
        assert "isolated" not in json.dumps(failure)
        assert str(path) not in json.dumps(failure)

        with connect(path) as conn:
            conn.execute(repair)
        assert client.get("/health").json()["database"] == "ok"
