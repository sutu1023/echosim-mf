import io

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from echosim.access import provision_user
from echosim.app import create_app
from echosim.evidence import official_case


def test_case_search_and_scope(tmp_path):
    path = tmp_path / "project.sqlite"
    app = create_app(path)
    with (
        TestClient(app) as analyst,
        TestClient(app) as reviewer,
        TestClient(app) as outsider,
    ):
        for username, role, client in [
            ("owner", "analyst", analyst),
            ("read", "reviewer", reviewer),
            ("other", "analyst", outsider),
        ]:
            provision_user(path, username, username, role, "local-case-password")
            assert (
                client.post(
                    "/api/v1/auth/login",
                    json={"username": username, "password": "local-case-password"},
                ).status_code
                == 200
            )
        project_id = analyst.post(
            "/api/v1/projects", json={"name": "同一材料双入口"}
        ).json()["id"]
        base = "/api/v1/projects/" + project_id
        assert (
            analyst.post(base + "/reviewers", json={"username": "read"}).status_code
            == 201
        )
        assert (
            analyst.get(base + "/evidence/search", params={"q": "处分"}).json() == []
        )  # EVD-004

        blank = io.BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(blank)
        for data in [b"unreadable", blank.getvalue()]:
            output = analyst.post(
                base + "/documents",
                files={"file": ("failed.pdf", data, "application/pdf")},
            )
            assert output.status_code == 422 and output.json()["detail"]["code"] in {
                "invalid_pdf",
                "empty_pdf",
            }
        assert analyst.get(base + "/documents").json() == []  # EVD-002

        name, data = official_case()
        expected = "96b600dde44afaf041ed2d9f9265843517e069b104c603080664934c2f63e877"
        first = analyst.post(
            base + "/documents", files={"file": (name, data, "application/pdf")}
        ).json()
        second = analyst.post(base + "/documents/case").json()  # EVD-001
        assert first["id"] == second["id"] and second["created"] is False
        assert (first["page_count"], first["byte_count"], first["sha256"]) == (
            25,
            2893754,
            expected,
        )
        assert len(analyst.get(base + "/documents").json()) == 1
        results = reviewer.get(
            base + "/evidence/search", params={"q": "校方作出处分的时间线"}
        ).json()
        assert 7 in [hit["page"] for hit in results[:3]]  # EVD-003
        chunk = next(hit for hit in results if hit["page"] == 7)
        assert reviewer.get(base + "/evidence/chunks/" + chunk["id"]).json() == chunk
        docurl = base + "/documents/" + first["id"]
        for page in (1, 7, 25):
            item = reviewer.get(docurl + "/pages/" + str(page)).json()
            assert (
                item["page"] == page
                and item["document_id"] == first["id"]
                and item["text"]
            )
            if page == 7:
                assert "记过处分" in item["text"] and "时间线" in item["text"]
        assert reviewer.get(docurl + "/pages/26").status_code == 404  # EVD-006
        assert reviewer.get(docurl + "/pdf").content == data
        assert reviewer.post(base + "/documents/case").status_code == 403  # EVD-005
        assert (
            reviewer.post(
                base + "/documents", files={"file": ("bad.pdf", b"bad")}
            ).status_code
            == 403
        )
        assert outsider.get(base + "/evidence/chunks/" + chunk["id"]).status_code == 404
        assert outsider.post(base + "/documents/case").status_code == 404
        other = outsider.post("/api/v1/projects", json={"name": "另一个项目"}).json()[
            "id"
        ]
        other_base = "/api/v1/projects/" + other
        assert (
            outsider.get(other_base + "/documents/" + first["id"] + "/pdf").status_code
            == 404
        )
        assert (
            outsider.get(other_base + "/evidence/search", params={"q": "时间线"}).json()
            == []
        )
