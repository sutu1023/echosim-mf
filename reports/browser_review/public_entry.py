# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.58.0", "pypdf==7.2.0"]
# ///
"""Independently exercise the live Pages redirect and its authorized IP session."""
import argparse
from datetime import datetime
import getpass
import json
import re
import sys
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright

from common import enter_demo, get_json, require, stage
import feed
import graph
import workspace


ENTRY = "https://sutu1023.github.io/echosim-mf/"
APP = "https://123.56.205.2/"


def open_entry(page, fragment=""):
    page.goto(ENTRY + fragment, wait_until="commit")
    expect(page).to_have_url(APP + fragment, timeout=20000)


def password_login(page, username, password):
    require(page.url.startswith(APP), "只在既有 HTTPS 原站登录")
    page.get_by_label("账号", exact=True).fill(username)
    page.get_by_label("密码", exact=True).fill(password)
    page.get_by_role("button", name="登录", exact=True).click()


def logout(page):
    page.get_by_role("button", name="退出登录").click()
    expect(page.get_by_role("button", name="登录", exact=True)).to_be_visible()


def verify(browser, project_id, run_id, username, password):
    project = "#/projects/" + project_id
    run = project + "/runs/" + run_id
    account = browser.new_context(locale="zh-CN")
    page = account.new_page()
    open_entry(page)
    expect(page.get_by_role("button", name="登录", exact=True)).to_be_visible()
    health = get_json(page, APP + "health")
    require(health.get("status") == "ok" and health.get("database") == "ok", "公网健康接口未就绪")
    manual = browser.new_context(java_script_enabled=False)
    fallback = manual.new_page()
    fallback.goto(ENTRY)
    link = fallback.get_by_role("link", name="进入工作台")
    expect(link).to_have_attribute("href", APP)
    link.click()
    expect(fallback).to_have_url(APP)
    manual.close()

    open_entry(page, run)
    # Enter credentials only after the browser has verified the exact IP origin.
    password_login(page, username, password)
    expect(page.get_by_text("运行标识 " + run_id, exact=True)).to_be_visible()
    user = get_json(page, APP + "api/v1/auth/me")
    require(user["role"] == "reviewer", "深链复核需使用有授权的正式复核员")
    expected_project = get_json(page, APP + "api/v1/projects/" + project_id)
    open_entry(page, project)
    expect(page.get_by_role("heading", name=expected_project["name"], exact=True)).to_be_visible()
    open_entry(page, run)
    expect(page.get_by_text("运行标识 " + run_id, exact=True)).to_be_visible()
    require(get_json(page, APP + "api/v1/auth/me")["id"] == user["id"], "再次进入后正式身份变化")
    logout(page)
    account.close()

    visitor = browser.new_context(locale="zh-CN")
    page = visitor.new_page()
    open_entry(page, run)
    with page.expect_response(lambda r: r.url == APP + "api/v1/auth/demo" and r.request.method == "POST") as created:
        page.get_by_role("button", name="以复核员体验").click()
    data = created.value.json()
    own = f"#/projects/{data['project_id']}/runs/{data['run_id']}"
    require(data["project_id"] != project_id and data["run_id"] != run_id, "体验身份进入了正式历史项目")
    expect(page).to_have_url(APP + own)
    expect(page.get_by_text("运行标识 " + data["run_id"], exact=True)).to_be_visible()
    with page.expect_response(APP + "api/v1/projects/" + project_id) as denied:
        open_entry(page, run)
    require(denied.value.status == 404, f"非成员访问应返回 404，实际 {denied.value.status}")
    expect(page.get_by_role("alert")).to_be_visible()
    logout(page)
    visitor.close()
    return {"browser": browser.version, "tested_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds"),
            "public_health": health["status"], "manual_entry": True, "authenticated_deep_link": True,
            "restored_session": True, "browser_private_demo": True, "unrelated_project_status": denied.value.status}


def verify_candidate(browser, project_id, run_id, username, password):
    desktop, phone = {"width":1440, "height":900}, {"width":390, "height":844}
    visitor = browser.new_context(locale="zh-CN", viewport=desktop)
    page = visitor.new_page()
    open_entry(page)
    run = enter_demo(page, APP)
    private_route = page.url
    result = {"desktop": workspace.check(page, run), "graph": graph.check(page, run)}
    page.get_by_role("button", name="双平台事件流", exact=True).click()
    result["parents"] = feed.check(page, run)
    page = visitor.new_page()
    page.set_viewport_size(phone)
    page.goto(private_route)
    result["phone"] = workspace.check(page, run)
    stage(page, "图谱构建")
    visible = page.locator('svg [aria-label^="查看实体 "]')
    expect(visible).to_have_count(8)
    logout(page)
    visitor.close()
    # Use the same ordinary reader for both viewport sizes and the same saved run.
    reader = browser.new_context(locale="zh-CN", viewport=desktop)
    page = reader.new_page()
    fragment = f"#/projects/{project_id}/runs/{run_id}"
    open_entry(page, fragment)
    password_login(page, username, password)
    api_run = APP + "api/v1" + fragment[1:]
    result["formal_desktop"] = workspace.opening(page, api_run)
    formal = get_json(page, APP + "api/v1/auth/me")
    require(formal["role"] == "reviewer" and not formal.get("demo_project_id"), "需要正式复核员身份")
    page = reader.new_page()
    page.set_viewport_size(phone)
    open_entry(page, fragment)
    result["formal_phone"] = workspace.opening(page, api_run)
    expect(page.get_by_text("运行标识 " + run_id, exact=True)).to_be_visible()
    logout(page)
    reader.close()
    return {"browser": browser.version, "tested_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds"), **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--channel")
    parser.add_argument("--candidate", action="store_true", help="通过 Pages 在同一体验副本复测最终工作台，另核验正式历史运行首屏")
    parser.add_argument("--credentials-stdin", action="store_true", help="从标准输入接收含 username、password 的 JSON")
    args = parser.parse_args()
    require(all(re.fullmatch(r"[a-zA-Z0-9_-]+", s) for s in (args.project, args.run)), "项目或运行标识非法")
    if args.credentials_stdin:
        credentials = json.load(sys.stdin)
        username, password = credentials["username"], credentials["password"]
    else:
        username, password = input("正式复核员账号："), getpass.getpass("密码：")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel)
        check = verify_candidate if args.candidate else verify
        result = check(browser, args.project, args.run, username, password)
        print(json.dumps(result, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    main()
