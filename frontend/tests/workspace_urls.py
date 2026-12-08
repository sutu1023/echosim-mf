"""UI-005/006 and REL-007 from two real development origins; use a disposable local database."""
import argparse
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def confirm(page, label):
    with page.expect_popup() as opening:
        page.get_by_role("button", name=label, exact=True).click()
    popup = opening.value
    popup.wait_for_url(re.compile(r"^https?://[^/?#]+/auth/workspace$"), wait_until="commit")
    origin = urlsplit(popup.url)
    popup.get_by_role("button", name="授权并返回工作台", exact=True).click()
    return origin.scheme + "://" + origin.netloc


def check(context, root):
    page = context.new_page()
    page.goto(root + "?entry=legacy")
    expect(page).to_have_url(root)
    service = confirm(page, "以复核员体验")
    expect(page.locator(".run-completion")).to_be_visible()
    run = page.get_by_label("历史运行").input_value()
    page.get_by_role("button", name="复制运行链接", exact=True).click()
    share = page.evaluate("navigator.clipboard.readText()")
    assert share.startswith(root + "#/projects/") and share.endswith("/runs/" + run)
    expect(page).to_have_url(root)

    page.get_by_role("button", name="研判报告", exact=True).click()
    expect(page.locator(".report-document")).to_be_visible()
    page.reload()
    expect(page.locator(".report-document")).to_be_visible()
    expect(page).to_have_url(root)
    page.go_back()
    expect(page.get_by_label("历史运行")).to_have_value(run)
    page.go_forward()
    expect(page.locator(".report-document")).to_be_visible()
    page.get_by_role("button", name="材料来源", exact=True).click()
    page.get_by_label("物理页码").fill("7")
    page.get_by_role("button", name="打开原文", exact=True).click()
    page.get_by_role("button", name=re.compile("查看 PDF")).click()
    dialog = page.get_by_role("dialog", name="材料原始 PDF")
    expect(dialog.locator("iframe")).to_have_attribute("src", re.compile(r"^blob:.*#page=7$"))
    expect(page).to_have_url(root)
    dialog.get_by_role("button", name="关闭预览").click()

    receiver = context.new_page()
    receiver.goto(share.replace(root, root + "?entry=legacy", 1))
    expect(receiver).to_have_url(root)
    confirm(receiver, "登录或继续已有会话")
    expect(receiver.get_by_label("历史运行")).to_have_value(run)
    expect(page.locator(".reader")).to_be_visible()
    receiver.get_by_role("button", name="退出登录").click()
    expect(receiver.get_by_role("button", name="登录或继续已有会话")).to_be_visible()
    page.reload()
    expect(page.get_by_role("button", name="登录或继续已有会话")).to_be_visible()
    page.go_back()
    expect(page.get_by_role("button", name="登录或继续已有会话")).to_be_visible()
    expect(page).to_have_url(root)

    receiver.goto(root + "?entry=legacy#/projects/unavailable/runs/unavailable")
    expect(receiver).to_have_url(root)
    confirm(receiver, "以复核员体验")
    expect(receiver.get_by_role("alert")).to_contain_text("找不到")
    expect(receiver.locator(".run-completion")).to_have_count(0)
    expect(receiver).to_have_url(root)

    # Hash-only navigation is same-document. Recheck even when the incoming project
    # matches the one on screen; restore this explicit share only until it is read.
    page.goto(root)
    confirm(page, "以复核员体验")
    page.get_by_role("button", name="材料来源", exact=True).click()
    expect(page.locator(".reader")).to_be_visible()
    original = context.new_page()
    original.goto(service + "/health")
    revoke = "async () => (await fetch('/api/v1/auth/logout', { method: 'POST' })).status"
    assert original.evaluate(revoke) == 204
    page.goto(share.split("/runs/")[0], wait_until="commit")
    expect(page.get_by_role("button", name="以复核员体验")).to_be_visible()
    expect(page).to_have_url(root)
    confirm(page, "以复核员体验")
    expect(page.locator(".reader")).to_be_visible()
    expect(page.locator(".run-completion")).to_have_count(0)

    assert original.evaluate(revoke) == 204
    page.reload()
    confirm(page, "以复核员体验")
    expect(page.locator(".run-completion")).to_be_visible()
    expect(page).to_have_url(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", default="http://localhost:4173/echosim-mf/")
    parser.add_argument("--channel", default="chrome")
    args = parser.parse_args()
    endpoint = urlsplit(args.pages)
    if endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("此开发用例使用本地隔离数据库。")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel)
        context = browser.new_context(locale="zh-CN")
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=endpoint.scheme + "://" + endpoint.netloc)
        check(context, args.pages)
        context.close()
        browser.close()
    print("UI-005/006、REL-007 双来源浏览器通过")
