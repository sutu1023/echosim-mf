"""Check scroll ownership and navigate real pages, rounds, sources and the full PDF."""
import os
from pathlib import Path
import re
import secrets
import subprocess
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect
from pypdf import PdfReader

from common import event_number, get_json, in_view, require, stage, verify_source


def opening(page, run):
    feed = page.locator(".event-panel")
    feed.locator("article").first.wait_for()
    viewport = page.viewport_size
    scroll = page.evaluate("() => [scrollY, document.querySelector('.work-main').scrollTop]")
    require(scroll == [0, 0], f"测量前页面已滚动：{scroll}")
    round_picker = feed.get_by_role("combobox", name="事件轮次")
    bounds = round_picker.bounding_box()
    if viewport["width"] == 390:
        require(bounds and bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= viewport["height"],
                f"初始轮次控件下沿 {bounds['y'] + bounds['height']:.1f}px，视口高度 {viewport['height']}px")
        round_picker.select_option("40")
        expect(feed.locator("article")).to_have_count(8)
        return {"initial_scroll": scroll, "round_control_bottom": round(bounds["y"] + bounds["height"])}
    first_lines = []
    for column in feed.locator(".event-columns > section").all():
        first = column.locator("article p").first
        result = first.evaluate("""e => {
            const node = e.firstChild, r = document.createRange();
            r.setStart(node, 0); r.setEnd(node, 1);
            const b = r.getBoundingClientRect();
            return {top:b.top, bottom:b.bottom, left:b.left, right:b.right};
        }""")
        first_lines.append(result)
    require(len(first_lines) == 2 and all(0 <= r["top"] and r["bottom"] <= viewport["height"] and
            0 <= r["left"] < r["right"] <= viewport["width"] for r in first_lines),
            f"两个平台首条正文开头的下沿为 {[round(r['bottom']) for r in first_lines]}px，视口高度 {viewport['height']}px")
    return {"initial_scroll": scroll, "platform_first_text_bottoms": [round(r["bottom"]) for r in first_lines]}


def page_option(scope, number):
    picker = scope.get_by_role("combobox", name=re.compile("页"))
    picker.select_option(str(number))


def assert_fits(page):
    widths = page.evaluate("""() => [innerWidth, document.documentElement.scrollWidth,
                                     document.querySelector('.work-main').scrollWidth]""")
    require(max(widths[1:]) <= widths[0] + 1, f"页面横向溢出：{widths}")


def scroll_workspace(page):
    main, sidebar = page.locator(".work-main"), page.locator(".sidebar")
    identity, logout = sidebar.locator(".identity"), sidebar.get_by_role("button", name="退出登录")
    page.evaluate("() => {window.scrollTo(0,0); document.querySelector('.work-main').scrollTo(0,0)}")
    if page.viewport_size["width"] == 390:
        assert_fits(page)
        require(sidebar.bounding_box()["height"] < 120, "窄屏工作区顶栏占用过多高度")
        in_view(page, identity)
        in_view(page, logout)
        menu = sidebar.get_by_role("button", name="菜单")
        menu.click()
        expect(sidebar.get_by_role("link", name=re.compile("项目工作区"), exact=False).last).to_be_visible()
        expect(menu).to_have_attribute("aria-expanded", "true")
        menu.click()
        expect(menu).to_have_attribute("aria-expanded", "false")
        return {"top_bar_height": round(sidebar.bounding_box()["height"])}
    controls = [sidebar, identity, logout]
    before = [element.bounding_box()["y"] for element in controls]
    page.mouse.move(900, 680)
    page.mouse.wheel(0, 1100)
    page.wait_for_function("window.scrollY + document.querySelector('.work-main').scrollTop > 100")
    after = [element.bounding_box()["y"] for element in controls]
    moved = main.evaluate("e => e.scrollTop")
    require(moved > 100 and all(abs(y - x) <= 1 for x,y in zip(before,after)),
            f"右区 scrollTop={moved}，侧栏/身份/退出滚动前后={before}/{after}")
    in_view(page, identity)
    in_view(page, logout)
    return {"right_scroll": moved, "sidebar_top": after[0], "logout_top": round(after[-1])}


def check(page, run):
    project = run.rsplit("/runs/", 1)[0]
    feed = page.locator(".event-panel")
    expect(feed.locator("article").first).to_be_visible()
    initial = opening(page, run)
    geom = scroll_workspace(page)
    expect(page.locator(".identity")).to_contain_text("复核员")
    expect(page.get_by_role("button", name=re.compile("启动新的推演|^启动推演$"))).to_have_count(0)
    expect(page.locator(".propagation-panel")).not_to_be_visible()
    expect(page.locator(".replay-section")).not_to_be_visible()
    events = get_json(page, run + "/events")
    require(len(events) == 320, "预置案例应含 320 条事件")
    round_picker = feed.get_by_role("combobox", name=re.compile("轮"))
    round_picker.select_option("40")
    expect(feed.locator("article")).to_have_count(8)
    for platform in ("forum", "shortpost"):
        column = feed.locator(".event-columns > section").filter(has_text="论坛平台" if platform == "forum" else "短帖平台")
        texts = column.locator("article").all_inner_texts()
        expected = [e for e in events if e["platform"] == platform and e["round"] == 40]
        require(len(texts) == len(expected) == 4 and
                all(event_number(e["ordinal"]).search(text) and e["text"] in text for e,text in zip(expected,texts)),
                f"{platform} 末轮编号或原文不匹配")
    last_event = events[-1]
    last_parent = get_json(page, run + "/events/" + last_event["parent_id"])
    feed.locator("article").filter(has_text=event_number(last_event["ordinal"])).get_by_role("button", name="查看关联原帖").click()
    parent_dialog = page.get_by_role("dialog")
    in_view(page, parent_dialog)
    expect(parent_dialog).to_contain_text(last_parent["text"])
    expect(parent_dialog).to_contain_text(event_number(last_parent["ordinal"]))
    page.keyboard.press("Escape")
    if page.viewport_size["width"] == 390:
        columns = feed.locator(".event-columns > section")
        upper, lower = columns.nth(0).bounding_box(), columns.nth(1).bounding_box()
        require(lower["y"] >= upper["y"] + upper["height"] - 1, "窄屏事件栏未按单列排列")
        assert_fits(page)
    page.get_by_role("button", name="逐轮传播图", exact=True).click()
    expect(page.locator(".propagation-panel")).to_be_visible()
    page.get_by_role("button", name="历史回放", exact=True).click()
    expect(page.locator(".replay-section")).to_be_visible()
    page.get_by_role("button", name="下一条", exact=True).click()
    expect(page.locator(".replay-section")).to_contain_text(events[1]["text"])

    stage(page, "环境搭建")
    roles = get_json(page, run + "/replay")["environment"]["roles"]
    cards = page.locator(".cast-card")
    expect(cards).to_have_count(6)
    observed = []
    for n in range(1, 10):
        page_option(page, n)
        observed.extend(cards.locator("h4").all_text_contents())
    require(observed == [r["identity"] for r in roles], "各页角色缺失、重复或排序错误")
    last = roles[-1]
    cards.filter(has_text=last["identity"]).get_by_role("button", name=re.compile("依据")).click()
    verify_source(page, page.locator(".panel"), project, last["source"])
    page.get_by_label("群体类别").select_option("学生")
    expect(cards).to_have_count(6)
    require(all(c == "学生" for c in cards.locator(".pill").all_text_contents()), "筛选后仍显示其他群体")
    page_option(page, 2)
    expect(cards).to_have_count(sum(r["category"] == "学生" for r in roles) - 6)
    assert_fits(page)

    stage(page, "研判报告")
    report = get_json(page, run + "/report")
    document = page.locator(".report-document")
    sections = report["content"]["sections"]
    expect(document.locator(".report-section")).to_have_count(1)
    last_chapter = sections[-1]
    document.get_by_label("报告章节").select_option(last_chapter["id"])
    section = document.locator(".report-section")
    expect(section.get_by_role("heading")).to_have_text(last_chapter["title"])
    for kind in ("material", "event"):
        ref = next(r for r in last_chapter["references"] if r["kind"] == kind)
        section.get_by_role("button", name=re.compile(r"\b" + ref["alias"] + r"\b")).click()
        if kind == "material":
            verify_source(page, section, project, ref)
        else:
            recorded = get_json(page, run + "/events/" + ref["id"])
            expect(section.locator(".source-text p")).to_have_text(recorded["text"])
    assert_fits(page)
    with page.expect_download() as saved:
        document.get_by_role("button", name="导出 PDF").click()
    reader = PdfReader(saved.value.path())
    full_text = "".join("".join(page.extract_text().split()) for page in reader.pages)
    for entry in sections:
        require(entry["title"] in full_text and "".join(entry["text"].split())[:22] in full_text,
                f"下载 PDF 缺少章节正文：{entry['title']}")
    return {**initial, **geom, "round_40_events": 8, "last_parent": last_parent["ordinal"],
            "roles": len(observed), "last_role_page": last["source"]["page"],
            "chapters": len(sections), "full_pdf_pages": len(reader.pages)}


def history(page, run):
    require(urlsplit(run).hostname in {"127.0.0.1", "localhost", "::1"}, "对话分页造数只允许独立临时实例")
    uri = run + "/dialogue"
    for index in range(7):
        body = {"kind": "report", "question": f"第{index+1}次复核，请说明观察依据。", "role_ids": []}
        posted = page.request.post(uri, data=body)
        require(posted.status == 201, f"创建临时对话失败 HTTP {posted.status}")
    saved = [item["question"] for item in get_json(page, uri)["items"]]
    stage(page, "深度互动")
    cards = page.locator(".dialogue-item")
    expect(cards).to_have_count(5)
    seen = cards.locator("h4").all_text_contents()
    page_option(page, 2)
    expect(cards).to_have_count(2)
    require(seen + cards.locator("h4").all_text_contents() == saved, "两页对话与已保存顺序不符")
    return {"saved_dialogues": len(saved), "items_per_page": [5, 2]}


def project_list(page, base, database):
    require(urlsplit(base).hostname in {"127.0.0.1", "localhost", "::1"} and database,
            "项目分页需传入本地隔离服务的 --local-db")
    username, password = "qa-" + uuid4().hex, secrets.token_urlsafe(24)
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "ECHOSIM_DB_PATH": str(Path(database).resolve()), "PYTHONPATH": str(root / "backend")}
    subprocess.run(["uv", "run", "--frozen", "--python", "3.12", "python", "-m", "echosim.manage", "create-user",
                    "--username", username, "--display-name", "分页验收员", "--role", "analyst", "--password-stdin"],
                   input=password + "\n", text=True, capture_output=True, check=True, cwd=root, env=env)
    page.goto(base)
    page.get_by_label("账号", exact=True).fill(username)
    page.get_by_label("密码", exact=True).fill(password)
    page.get_by_role("button", name="登录", exact=True).click()
    expect(page.get_by_text("暂无项目。", exact=False)).to_be_visible()
    uri = base.rstrip("/") + "/api/v1/projects"
    for number in range(12):
        require(page.request.post(uri, data={"name": f"工作台分页复测项目 {number+1}"}).status == 201,
                "测试账号创建项目失败")
    ordered = [row["name"] for row in get_json(page, uri)]
    page.reload()
    links = page.locator(".project-row")
    expect(links).to_have_count(10)
    seen = links.locator("strong").all_text_contents()
    page_option(page, 2)
    expect(links).to_have_count(2)
    require(seen + links.locator("strong").all_text_contents() == ordered, "项目分页遗漏或重排")
    links.last.click()
    expect(page.get_by_role("heading", name=ordered[-1], exact=True)).to_be_visible()
    return {"projects": len(ordered), "items_per_page": [10, 2]}
