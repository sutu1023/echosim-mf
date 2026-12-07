"""SIM-002/008/009. Run against an isolated local EchoSim with the demo case.

uv run --no-project --with playwright --python 3.12 frontend/tests/parent_posts.py http://127.0.0.1:8097
"""
import re
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check_parent_posts(page, base):
    page.goto(base)
    page.get_by_role("button", name="以复核员体验").click()
    panel = page.locator(".event-panel")
    expect(panel).to_be_visible()
    project, run = re.fullmatch(r"/projects/([^/]+)/runs/([^/]+)", urlsplit(page.url).fragment).groups()
    url = f"{base}/api/v1/projects/{project}/runs/{run}/events"
    events = {e["ordinal"]: e for e in page.request.get(url).json()}
    dialog = page.get_by_role("dialog", name="关联原帖")

    def button(ordinal):
        panel.get_by_label("事件轮次").select_option(str(events[ordinal]["round"]))
        card = panel.locator(".event-card").filter(has_text=re.compile(fr"#{ordinal}\b"))
        return card.get_by_role("button", name="查看关联原帖")

    for child, parent in [(266, 115), (118, 24), (284, 283)]:
        assert events[child]["parent_id"] == events[parent]["id"]
        trigger = button(child)
        trigger.click()
        expect(dialog).to_be_in_viewport(ratio=1)
        expect(dialog.get_by_text(events[parent]["text"], exact=True)).to_be_visible()
        expect(dialog).to_contain_text(f"#{parent}")
        expect(dialog).to_contain_text(f"第 {events[parent]['round']} 轮")
        if events[parent]["parent_id"]:
            grandparent = next(e for e in events.values() if e["id"] == events[parent]["parent_id"])
            dialog.get_by_role("button", name="查看关联原帖").click()
            expect(dialog.get_by_text(grandparent["text"], exact=True)).to_be_visible()
        if child == 118:
            dialog.get_by_role("button", name="关闭").click()
        else:
            page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(trigger).to_be_focused()
        expect(trigger).to_be_in_viewport()

    # Make a valid saved parent absent from the feed, as in a partial cache.
    parent = events[115]
    page.route(url + "?*", lambda route: route.fulfill(
        json=[e for e in events.values() if e["id"] != parent["id"]]
    ))
    late = []
    attempts = [
        (404, {"detail": {"message": "找不到本次运行的发言。"}}),
        (200, {**parent, "platform": "forum"}),
        (200, {**parent, "ordinal": events[266]["ordinal"]}),
        (200, {**parent, "run_id": "other-run"}),
        (200, parent),
    ]

    def reply(route):
        if attempts:
            status, payload = attempts.pop(0)
            route.fulfill(status=status, json=payload)
        else:
            late.append(route)

    page.route(url + "/" + parent["id"], reply)
    page.reload()
    button(266).click()
    for _ in range(4):
        expect(dialog.get_by_role("alert")).to_be_visible()
        expect(dialog.get_by_text(parent["text"], exact=True)).to_have_count(0)
        dialog.get_by_role("button", name="重试").click()
    expect(dialog.get_by_text(parent["text"], exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    button(266).click()
    expect(dialog.get_by_role("status")).to_be_visible()
    page.keyboard.press("Escape")
    button(284).click()
    assert len(late) == 1
    late.pop().fulfill(json=parent)
    expect(dialog.get_by_text(events[283]["text"], exact=True)).to_be_visible()
    expect(dialog.get_by_text(parent["text"], exact=True)).to_have_count(0)


if __name__ == "__main__":
    with sync_playwright() as automation:
        browser = automation.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        check_parent_posts(page, sys.argv[1].rstrip("/"))
        browser.close()
