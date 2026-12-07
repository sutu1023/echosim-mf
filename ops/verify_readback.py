"""Read a completed Wuhan case through the normal API and fingerprint its evidence."""

import argparse
import getpass
import hashlib
import http.cookiejar
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

CASE_SHA256 = "96b600dde44afaf041ed2d9f9265843517e069b104c603080664934c2f63e877"


def fingerprint(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def readback(base_url, project, run, username, password):
    origin = urlsplit(base_url)
    require(
        origin.hostname
        and not (origin.username or origin.password or origin.query or origin.fragment),
        "入口必须为不含凭据和查询串的 HTTP(S) 地址",
    )
    require(
        origin.scheme == "https"
        or (
            origin.scheme == "http"
            and origin.hostname in {"localhost", "127.0.0.1", "::1"}
        ),
        "公网入口需要 HTTPS",
    )
    browser = build_opener(
        ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    def api(path, *, method="GET", form=None, binary=False):
        body = None if form is None else json.dumps(form).encode()
        request = Request(
            base_url.rstrip("/") + "/api/v1" + path,
            method=method,
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with browser.open(request, timeout=20) as response:
            payload = response.read()
        if binary:
            return payload
        return json.loads(payload) if payload else None

    api("/auth/login", method="POST", form={"username": username, "password": password})
    try:
        project_path = "/projects/" + quote(project, safe="")
        run_path = project_path + "/runs/" + quote(run, safe="")
        api(project_path)
        documents = api(project_path + "/documents")
        original = next(
            (doc for doc in documents if doc["sha256"] == CASE_SHA256), None
        )
        require(original and original["page_count"] == 25, "项目缺少原始 25 页案例")
        doc_path = project_path + "/documents/" + quote(original["id"], safe="")
        actual_pdf = hashlib.sha256(api(doc_path + "/pdf", binary=True)).hexdigest()
        require(actual_pdf == CASE_SHA256, "原 PDF 字节不一致")
        seventh_page = api(doc_path + "/pages/7")
        require(
            "本周期关键事件回顾" in "".join(seventh_page["text"].split()),
            "物理第七页不符",
        )

        replay = api(run_path + "/replay")
        events = replay["events"]
        env = replay["environment"]
        steps = env["rounds"] * len(env["platforms"]) * env.get("steps_per_platform", 2)
        require(
            replay["run"]["status"] == "completed"
            and replay["run"]["total_steps"] == replay["run"]["completed_steps"] == steps
            and len({e["id"] for e in events}) == steps
            and [e["ordinal"] for e in events] == list(range(1, steps + 1)),
            "运行的事件和检查点须与保存快照中的总位置一致",
        )
        report = api(run_path + "/report")
        require(
            report["status"] == "complete" and report["version_id"], "缺少已完成报告"
        )
        sections = report["content"]["sections"]
        supported = next(
            (
                part
                for part in sections
                if part["supported"]
                and {"material", "event"} <= {ref["kind"] for ref in part["references"]}
            ),
            None,
        )
        require(supported, "找不到同时引用材料及发言的结论")
        material = next(
            ref for ref in supported["references"] if ref["kind"] == "material"
        )
        action = next(ref for ref in supported["references"] if ref["kind"] == "event")
        chunk = api(project_path + "/evidence/chunks/" + quote(material["id"], safe=""))
        source_page = api(
            project_path
            + "/documents/"
            + quote(material["document_id"], safe="")
            + "/pages/"
            + str(material["page"])
        )
        require(
            chunk["document_id"] == material["document_id"]
            and chunk["page"] == source_page["page"] == material["page"]
            and chunk["text"].strip(),
            "报告的材料引用无法定位原页",
        )
        linked_event = api(run_path + "/events/" + quote(action["id"], safe=""))
        require(
            linked_event["run_id"] == run
            and linked_event["id"] == action["id"]
            and linked_event["text"].strip(),
            "报告的发言引用无法定位运行事件",
        )
        tools = {
            entry["tool"]
            for entry in report["trace"]
            if entry["operation"] == "tools/call" and entry["result"] == "success"
        }
        require({"search_evidence", "read_run_events"} <= tools, "缺少报告取证工具记录")
        history = api(run_path + "/dialogue")["items"]
        require(
            {"report", "interview", "survey"} <= {item["kind"] for item in history},
            "缺少三类已保存对话",
        )
        return {
            "project": project,
            "run": run,
            "document": original["id"],
            "pdf_sha256": actual_pdf,
            "physical_page_7_sha256": fingerprint(seventh_page),
            "snapshot": replay["run"]["environment_id"],
            "event_count": len(events),
            "events_sha256": fingerprint(events),
            "report": report["version_id"],
            "report_sha256": fingerprint(report["content"]),
            "report_trace_sha256": fingerprint(report["trace"]),
            "dialogue_sha256": fingerprint(history),
            "cited_section": supported["title"],
            "cited_page": material["page"],
            "cited_page_sha256": fingerprint(source_page),
            "cited_chunk_sha256": fingerprint(chunk),
            "cited_event": action["id"],
            "cited_event_sha256": fingerprint(linked_event),
        }
    finally:
        api("/auth/logout", method="POST")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args()
    password = (
        sys.stdin.readline().rstrip("\r\n")
        if args.password_stdin
        else getpass.getpass("账号口令：")
    )
    try:
        data = readback(args.base_url, args.project, args.run, args.username, password)
    except HTTPError as exc:
        parser.exit(1, f"复核请求返回 HTTP {exc.code}\n")
    except (ValueError, KeyError, URLError, TimeoutError) as exc:
        parser.exit(1, f"复核未完成：{exc}\n")
    print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
