from fastapi.testclient import TestClient

from echosim.access import provision_user
from echosim.app import create_app
from echosim.model import ModelFailure, Reply


class GraphModel:
    name = "injected-graph-test"
    fault = None

    def complete(self, purpose, instruction, data, max_tokens):
        if self.fault == "timeout":
            raise ModelFailure("model_timeout", "模型响应超时。")
        if self.fault == "json":
            raise ModelFailure("model_invalid_json", "模型结构不可解析。")
        source = next(iter(data["sources"]))
        nodes = [
            {"id": "n1", "kind": "机构", "label": "武汉大学", "source": source},
            {"id": "n2", "kind": "议题", "label": "处分", "source": source},
        ]
        edge = {"from": "n1", "to": "n2", "label": "分析", "source": source}
        page = data["sources"][source]["page"]
        for item in [*nodes, edge]:
            item["summary"] = {"text": f"第{page}页记录了{item['label']}所涉及的治理问题。", "source_ids": [source]}
        if self.fault == "source":
            edge["source"] = "other-project"
        if self.fault == "endpoint":
            edge["to"] = "absent"
        if self.fault == "empty_summary":
            nodes[0]["summary"]["text"] = "  "
        if self.fault == "summary_source":
            edge["summary"]["source_ids"] = [next((s for s in data["sources"] if s != source), "unknown")]
        return Reply({"nodes": nodes, "edges": [edge]})


def create_project(app, client, path):
    provision_user(path, "analyst", "分析员", "analyst", "local-test-password")
    client.post(
        "/api/v1/auth/login",
        json={"username": "analyst", "password": "local-test-password"},
    )
    project = client.post("/api/v1/projects", json={"name": "材料实验"}).json()["id"]
    return "/api/v1/projects/" + project


def test_graph_publication_source_and_recovery(tmp_path):
    # GRF-003, GRF-010–012. A failed attempt leaves the complete version readable.
    path = tmp_path / "graph.db"
    model = GraphModel()
    app = create_app(path, model=model)
    with TestClient(app) as client, TestClient(app) as other:
        base = create_project(app, client, path)
        assert client.post(base + "/graph").status_code == 409
        assert client.post(base + "/documents/case").status_code == 200
        result = client.post(base + "/graph").json()
        assert result["status"] == "complete" and result["model"] == model.name
        for item in result["content"]["nodes"] + result["content"]["edges"]:
            cite = item["source"]
            summary = item["summary"]
            assert summary["method"] == "model" and summary["text"].count("治理问题。") == 2
            ids = summary["source_ids"]
            assert ids == list(dict.fromkeys(ids)) and cite["id"] in ids
            assert set(ids) < {ref["id"] for ref in item["sources"]}
            assert (
                client.get(base + "/evidence/chunks/" + cite["id"]).json()["page"]
                == cite["page"]
            )
        for fault in ("endpoint", "source", "json", "timeout", "empty_summary", "summary_source"):
            model.fault = fault
            assert client.post(base + "/graph").status_code in (502, 504)
            retained = client.get(base + "/graph").json()
            assert (
                retained["status"] == "failed"
                and retained["version_id"] == result["version_id"]
                and retained["content"] == result["content"]
            )
        model.fault = None
        assert client.post(base + "/graph").json()["status"] == "complete"
        provision_user(path, "review", "复核", "reviewer", "local-test-password")
        other.post(
            "/api/v1/auth/login",
            json={"username": "review", "password": "local-test-password"},
        )
        assert other.get(base + "/graph").status_code == 404
        version_url = base + "/graph/" + result["version_id"]
        assert other.get(version_url).status_code == 404
        client.post(base + "/reviewers", json={"username": "review"})
        assert other.get(base + "/graph").status_code == 200
        assert other.get(version_url).json() == result["content"]
        assert other.post(base + "/graph").status_code == 403


def test_provider_output_length_is_recognizable(monkeypatch):
    import httpx
    import pytest
    from echosim.model import ChatModel

    monkeypatch.setenv("LLM_BASE_URL", "https://compatible.invalid/v1")
    monkeypatch.setenv("LLM_MODEL_NAME", "fixture-model")
    monkeypatch.setenv("LLM_API_KEY", "isolated-test-value")

    def truncated(url, **options):
        assert "thinking" not in options["json"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "id": "provider-test-call",
                "usage": {"total_tokens": 10},
                "choices": [{"finish_reason": "length", "message": {"content": "{"}}],
            },
        )

    monkeypatch.setattr(httpx, "post", truncated)
    with pytest.raises(ModelFailure) as caught:
        ChatModel().complete("graph", "返回 JSON", {}, 32)
    assert (caught.value.code, caught.value.tokens, caught.value.provider_id) == (
        "model_output_limit",
        10,
        "provider-test-call",
    )
