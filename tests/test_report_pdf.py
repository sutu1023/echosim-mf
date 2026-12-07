import io
from pypdf import PdfReader
from fastapi.testclient import TestClient

from echosim.access import provision_user
from echosim.app import create_app
from echosim.db import connect
from echosim.report_pdf import material_excerpt
from test_report import ReportModel, completed_run
from test_simulation import new_run


def test_only_local_print_source_line_is_removed():
    raw = "事件原文 7/25\nfile:///Users/example/Downloads/p (1).html 7/25\n正文含 file:///notes.html 7/25\nfile:///notes.html\n结束"
    assert material_excerpt(raw) == "事件原文 7/25\n正文含 file:///notes.html 7/25\nfile:///notes.html\n结束"


def test_download_pins_published_version_and_offline_references(tmp_path):
    # RPT-006/007/008
    path, model = tmp_path / "pdf.db", ReportModel()
    app = create_app(path, model=model)
    with TestClient(app) as client, TestClient(app) as reader:
        base, run, env = completed_run(app, client, path, model)
        uri = base + "/runs/" + run + "/report"
        first = client.post(uri).json()
        model.report_fault = "unsupported"
        second = client.post(uri).json()
        model.report_fault = "timeout"
        assert client.post(uri).status_code == 504
        failed = client.get(uri).json()["attempt"]["id"]
        client.patch(
            base + "/skills/opinion-assessment", json={"enabled": False}
        ).raise_for_status()
        url = uri + "/versions/" + first["version_id"] + "/pdf"
        assert reader.get(url).status_code == 401
        provision_user(
            path, "pdfreader", "PDF复核", "reviewer", "example-only-password"
        )
        reader.post(
            "/api/v1/auth/login",
            json={"username": "pdfreader", "password": "example-only-password"},
        )
        assert reader.get(url).status_code == 404
        client.post(
            base + "/reviewers", json={"username": "pdfreader"}
        ).raise_for_status()
        foreign = new_run(client, base, env, "other-report")
        assert reader.get(url.replace(run, foreign)).status_code == 404
        assert reader.get(url.replace(first["version_id"], failed)).status_code == 404

        def counts():
            with connect(path) as conn:
                return [
                    conn.execute("SELECT count(*) FROM " + table).fetchone()[0]
                    for table in ("model_calls", "research_traces", "artifacts")
                ]

        before = counts()
        response = reader.get(url)
        assert response.status_code == 200, (
            response.text[:150] if response.status_code != 200 else ""
        )
        assert response.headers["Content-Type"] == "application/pdf"
        assert "attachment;" in response.headers["Content-Disposition"]
        pdf = PdfReader(io.BytesIO(response.content))
        text = "".join("".join(p.extract_text().split()) for p in pdf.pages)
        assert len(pdf.pages) >= 2 and "舆情研判报告" in text and "假设公告" in text
        assert (
            first["version_id"] in text and "证据附录" in text and "模拟发言#1" in text
        )
        assert any(p.get("/Annots") for p in pdf.pages) and pdf.named_destinations
        later = client.get(url.replace(first["version_id"], second["version_id"]))
        assert "依据不足" in "".join(
            p.extract_text() for p in PdfReader(io.BytesIO(later.content)).pages
        )
        assert counts() == before
