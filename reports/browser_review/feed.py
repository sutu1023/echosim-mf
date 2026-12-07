"""Open the original from the event feed and compare it with the saved event."""
import re
from uuid import uuid4
from urllib.parse import urlsplit

from playwright.sync_api import expect

from common import event_number, get_json, in_view, require


PAIRS = ((266, 115), (118, 24), (284, 283))


def select_round(feed, number):
    select = feed.locator("select").filter(has=feed.page.locator(f'option[value="{number}"]'))
    if select.count():
        select.first.select_option(str(number))


def trigger(feed, child):
    select_round(feed, child["round"])
    card = feed.locator("article").filter(has_text=event_number(child["ordinal"]))
    button = card.get_by_role("button", name=re.compile("查看关联原帖"))
    button.scroll_into_view_if_needed()
    return button


def check_parent(page, dialog, event):
    expect(dialog.get_by_text(event["text"], exact=True)).to_be_visible()
    bounds = in_view(page, dialog)
    require(bounds["x"] + bounds["width"] <= page.viewport_size["width"] + 1 and
            bounds["y"] + bounds["height"] <= page.viewport_size["height"] + 1, "原帖窗口超出视口边界")
    content = dialog.inner_text()
    require(event_number(event["ordinal"]).search(content), "缺少父帖准确序号")
    require(("短帖" if event["platform"] == "shortpost" else "论坛") in content, "缺少父帖平台")
    require(re.search(r"第\s*" + str(event["round"]) + r"\s*轮", content), "缺少父帖轮次")


def check(page, run):
    feed = page.locator(".event-panel")
    expect(feed.get_by_role("heading", name="双平台事件流")).to_be_visible()
    events = get_json(page, run + "/events")
    by_number = {e["ordinal"]: e for e in events}
    by_id = {e["id"]: e for e in events}
    results, failed = [], []
    for index, (child_no, expected_no) in enumerate(PAIRS):
        child = by_number[child_no]
        parent = get_json(page, run + "/events/" + child["parent_id"])
        require(parent["ordinal"] == expected_no, "验收输入不匹配武大预置案例")
        button = trigger(feed, child)
        before = button.bounding_box()["y"]
        button.click()
        # Locate the rendered full text first, even on the original build where
        # it sits tens of thousands of CSS pixels below the button.
        visible_source = page.get_by_role("dialog")
        legacy = feed.locator("aside.source-text")
        if not visible_source.count() and legacy.count():
            visible_source = legacy
        try:
            check_parent(page, visible_source, parent)
            if parent["parent_id"]:
                visible_source.get_by_role("button", name=re.compile("原帖|上一级")).click()
                check_parent(page, visible_source, by_id[parent["parent_id"]])
            if index % 2:
                visible_source.get_by_role("button", name=re.compile("关闭")).click()
            else:
                page.keyboard.press("Escape")
            expect(visible_source).not_to_be_visible()
            expect(button).to_be_focused()
            after = button.bounding_box()["y"]
            require(abs(before - after) <= 2, f"关闭后触发按钮从 y={before:.1f} 移到 {after:.1f}")
            results.append(f"E{child_no}→E{expected_no}")
        except AssertionError as error:
            failed.append(f"E{child_no}→E{expected_no} {error}")
            close = visible_source.get_by_role("button", name=re.compile("关闭"))
            if close.count():
                close.click()
    require(not failed, " | ".join(failed))
    return {"checked_parent_pairs": results}


def race_and_failure(page, run):
    require(urlsplit(run).hostname in {"127.0.0.1", "localhost", "::1"}, "故障注入仅在本地隔离实例运行")
    events = get_json(page, run + "/events")
    child = next(e for e in events if e["ordinal"] == 266)
    parent = get_json(page, run + "/events/" + child["parent_id"])
    event_url = run + "/events/" + parent["id"]
    pending = []
    def filter_feed(route):
        response = route.fetch()
        route.fulfill(response=response, json=[e for e in response.json() if e["id"] != parent["id"]])

    page.route(run + "/events?*", filter_feed)
    page.route(event_url, lambda route: pending.append(route))
    page.reload()
    feed = page.locator(".event-panel")
    feed.locator("article").first.wait_for()
    button = trigger(feed, child)
    dialog = page.get_by_role("dialog")

    def wait_for_lookup():
        with page.expect_request(event_url):
            button.click()
        expect(dialog).to_contain_text(re.compile("读取|加载"))
        in_view(page, dialog)

    wait_for_lookup()
    pending.pop().fulfill(status=503, json={"detail": {"message": "验收注入的暂时读取失败"}})
    expect(dialog).to_contain_text("验收注入的暂时读取失败")
    with page.expect_request(event_url):
        dialog.get_by_role("button", name=re.compile("重试")).click()
    pending.pop().fulfill(json=parent)
    check_parent(page, dialog, parent)
    page.keyboard.press("Escape")
    # A new mount clears successful lookups, much like reopening a historical run.
    page.reload()
    feed.locator("article").first.wait_for()
    button = trigger(feed, child)
    wait_for_lookup()
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    with page.expect_response(event_url):
        pending.pop().fulfill(json=parent)
    expect(dialog).not_to_be_visible()
    # Re-select another source while the previous response is in flight.
    wait_for_lookup()
    page.keyboard.press("Escape")
    another = next(e for e in events if e["ordinal"] == 284)
    trigger(feed, another).click()
    expected = next(e for e in events if e["id"] == another["parent_id"])
    check_parent(page, dialog, expected)
    with page.expect_response(event_url):
        pending.pop().fulfill(json=parent)
    check_parent(page, dialog, expected)
    page.keyboard.press("Escape")
    # Returned rows that do not describe this child's earlier direct parent must
    # not be shown, even if a server or an old cache provides a plausible body.
    for patch in ({"platform": "forum"}, {"run_id": "different-run"}, {"ordinal": 266}):
        button = trigger(feed, child)
        wait_for_lookup()
        pending.pop().fulfill(json={**parent, **patch, "text": "验收无效目标"})
        expect(dialog.get_by_role("alert")).to_be_visible()
        expect(dialog).not_to_contain_text("验收无效目标")
        page.keyboard.press("Escape")
    for status in (401, 404):
        button = trigger(feed, child)
        wait_for_lookup()
        pending.pop().fulfill(status=status, json={"detail": {"message": f"受控拒绝 {status}"}})
        if status == 401:
            # Global session expiry immediately unmounts the authenticated page.
            expect(page.get_by_role("button", name="登录", exact=True)).to_be_visible()
            page.reload()
            # The failure was injected in the browser. The isolated server
            # still holds its valid account and cookie.
            page.goto(run.split("/api/v1")[0] + "/#" + urlsplit(run).path.split("/api/v1")[1])
            feed.locator("article").first.wait_for()
        else:
            expect(dialog.get_by_role("alert")).to_contain_text("404")
            expect(dialog).not_to_contain_text(parent["text"])
            page.keyboard.press("Escape")
    project = run.rsplit("/runs/", 1)[0]
    environment = get_json(page, project + "/environments")[0]
    created = page.request.post(project + "/runs", data={"environment_id": environment["id"], "idempotency_key": uuid4().hex})
    require(created.status == 202, "临时库第二场运行未建立")
    second = created.json()["run_id"]
    button = trigger(feed, child)
    wait_for_lookup()
    next_url = page.url.split("#")[0] + "#/projects/" + project.rsplit("/", 1)[1] + "/runs/" + second
    page.goto(next_url)
    expect(page.get_by_text("运行标识 " + second, exact=True)).to_be_visible()
    with page.expect_response(event_url):
        pending.pop().fulfill(json=parent)
    expect(dialog).not_to_be_visible()
    expect(feed).not_to_contain_text(parent["text"])
    return {"transient_status": 503, "retried": parent["ordinal"], "new_selection": expected["ordinal"],
            "invalid_targets": 3, "access_statuses": [401, 404], "late_after_run_change": True}
