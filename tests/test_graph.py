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


def test_grf_010_012_each_claim_points_to_the_page_that_supports_it(tmp_path):
    from weasyprint import HTML

    pages = (
        "以下为验收用虚构材料。云桥学院开设晨读室，每周一向读者开放。晨读室由读者服务组管理。",
        "云桥学院委托青禾小组巡检晨读室。青禾小组每周五将巡检表交给读者服务组。",
    )
    pdf = HTML(string=f"<p>{pages[0]}</p><p style='break-before:page'>{pages[1]}</p>").write_pdf()

    class AdjacentFacts:
        name = "adjacent-facts-test"

        def __init__(self):
            self.calls = []

        def complete(self, purpose, instruction, data, max_tokens):
            available = {row["page"]: alias for alias, row in data["sources"].items()}
            self.calls.append(set(available))

            def described(fields, facts):
                # Reproduce the provider combining all visible facts but citing its first source.
                visible = [(available[p], text) for p, text in facts.items() if p in available]
                source = visible[0][0]
                return {**fields, "source": source,
                        "summary": {"text": "".join(text for _, text in visible), "source_ids": [source]}}

            school = {1: "云桥学院开设晨读室，每周一向读者开放。", 2: "云桥学院委托青禾小组巡检晨读室。"}
            group = {1: "晨读室由读者服务组管理。", 2: "读者服务组每周五接收青禾小组交来的巡检表。"}
            nodes = [described({"id": key, "label": label, "kind": kind}, facts)
                     for key, label, kind, facts in (("school", "云桥学院", "单位", school),
                                                     ("room", "晨读室", "场所", school),
                                                     ("group", "读者服务组", "机构", group))]
            if 2 in available:
                nodes.append(described({"id": "team", "label": "青禾小组", "kind": "机构"},
                                       {2: "青禾小组每周五提交巡检表。"}))
            edge = described({"from": "school", "to": "room", "label": "参与运营"}, school)
            return Reply({"nodes": nodes, "edges": [edge]})

    path = tmp_path / "two-pages.db"
    model = AdjacentFacts()
    app = create_app(path, model=model)
    with TestClient(app) as client:
        base = create_project(app, client, path)
        client.post(base + "/documents", files={"file": ("材料.pdf", pdf, "application/pdf")}).raise_for_status()
        result = client.post(base + "/graph")
        result.raise_for_status()
        content = result.json()["content"]
        for item in content["nodes"] + content["edges"]:
            summary = item["summary"]
            refs = [client.get(base + "/evidence/chunks/" + key).json() for key in summary["source_ids"]]
            cited_pages = {ref["page"] for ref in refs}
            expected_pages = {2} if item["label"] == "青禾小组" else {1, 2}
            for page, terms in ((1, ("开设", "周一", "管理")), (2, ("青禾", "巡检", "周五", "委托"))):
                mentioned = any(term in summary["text"] for term in terms)
                assert mentioned == (page in expected_pages)
                if mentioned:
                    assert page in cited_pages, (item["label"], summary["text"], cited_pages)
                    assert any(ref["page"] == page and any(term in ref["text"] for term in terms) for ref in refs)
            assert cited_pages == expected_pages
        assert model.calls == [{1}, {2}]
        assert content["coverage"]["chunks"] == 2 and content["coverage"]["batches"] == 1
        assert client.get(base + "/graph").json()["progress"] == {"completed": 1, "total": 1}


def test_grf_010_entity_summaries_keep_two_distinct_sentences_and_their_sources():
    from echosim.graph import merge_batches, validate_graph
    from echosim.graph_summaries import quoted_summary

    def published(*bodies):
        parts = []
        for page, text in enumerate(bodies, 1):
            ref = {"id": f"p{page}", "page": page, "document_id": "d", "filename": "材料.pdf"}
            contributions = [text] if isinstance(text, str) else text
            nodes = [{"id": str(i), "label": "云桥学院", "kind": "机构", "source": "s1",
                      "summary": {"text": contribution, "source_ids": ["s1"]}}
                     for i, contribution in enumerate(contributions)]
            parts.append(validate_graph({"nodes": nodes, "edges": []}, ref))
        return merge_batches(parts)["nodes"][0]["summary"]

    a = "云桥学院开设晨读室。"
    b = "晨读室周一开放。"
    c = "读者服务组负责管理。"
    d = "云桥学院委托青禾小组巡检晨读室。"
    e = "青禾小组每周五提交巡检表。"
    assert published(a + b + c) == {"method": "model", "text": a + b, "source_ids": ["p1"]}
    assert published(a + b, d + e, c, a) == {
        "method": "model", "text": a + d, "source_ids": ["p1", "p2", "p4"],
    }
    assert published(a, a) == {"method": "model", "text": a, "source_ids": ["p1", "p2"]}
    assert published((a + b, c), d + e) == {"method": "model", "text": a + d, "source_ids": ["p1", "p2"]}

    # Only the full three-sentence window is long enough to quote from this old fragment.
    refs, passages = [{"id": "old"}], {"old": ["甲。", "乙。", "丙丁戊。"]}
    assert quoted_summary(refs, passages, [["甲"]]) is None
    assert quoted_summary(refs, passages, [["甲"], ["戊"]])["text"] == "甲。乙。丙丁戊。"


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
