# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.58.0", "pypdf==7.2.0"]
# ///
"""Exercise the actual Pages build and first-party authorization across two sites."""

import argparse
from dataclasses import dataclass
from datetime import datetime
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader

from common import require, stage

PAGES = "https://sutu1023.github.io/echosim-mf/"
SERVICE = "https://123.56.205.2"
REQUESTED = ("97a419c362e84054bf81f1bda926b27d", "5f4972f4ea3842e78ac82cb5fcefa16e")
AUTHORIZED = ("004141f982c74767a48b2cd74fa32431", "e82ee46820c946708e9359b735c62d08")
PDF_SHA = "96b600dde44afaf041ed2d9f9265843517e069b104c603080664934c2f63e877"
DESKTOP, PHONE = {"width": 1440, "height": 900}, {"width": 390, "height": 844}
LOGIN = "登录或继续已有会话"
ORIGIN_PRIVACY_SETTINGS = {
    "enableThirdPartyCookieRestriction": True,
    "disableThirdPartyCookieMetadata": True,
    "disableThirdPartyCookieHeuristics": True,
}


@dataclass
class Sites:
    pages: str
    service: str

    def share(self, project, run=None):
        return self.pages + "#/projects/" + project + ("/runs/" + run if run else "")

    def original(self, project, run):
        return self.service + "/#/projects/" + project + "/runs/" + run


def new_tab(context, size=DESKTOP):
    page = context.new_page()
    page.set_viewport_size(size)
    # This setting is target-specific. Apply it before this tab loads either site.
    cdp = context.new_cdp_session(page)
    cdp.send("Network.enable")
    cdp.send("Network.setCookieControls", ORIGIN_PRIVACY_SETTINGS)
    return page


def verify_cookie_policy(context):
    # Two reserved addresses serve a harmless marker, without contacting a website.
    # Check actual browser behavior separately from the real application's requests.
    a, b = "https://echosim-host.invalid/", "https://echosim-source.invalid/"
    page = new_tab(context)
    page.route(a, lambda route: route.fulfill(content_type="text/html", body="<p>host</p>"))
    page.route(b, lambda route: route.fulfill(content_type="text/html", body="<p>source</p>"))
    page.goto(b)
    page.evaluate("document.cookie='qa_cookie=present;SameSite=None;Secure;Path=/'")
    require("qa_cookie=present" in page.evaluate("document.cookie"), "第一方对照 Cookie 不可读")
    page.goto(a)
    page.set_content('<iframe src="' + b + '"></iframe>')
    iframe = page.frame(url=b)
    require(iframe and "qa_cookie=present" not in iframe.evaluate("document.cookie"), "跨站 Cookie 实际可读")
    page.close()


def open_target(page, sites, target=None):
    page.goto(target or sites.pages, wait_until="commit")
    expect(page).to_have_url(sites.pages, timeout=15000)
    expect(page.locator("#app")).to_be_attached()
    scripts = page.locator('script[type="module"][src]').evaluate_all("els => els.map(e => e.src)")
    require(scripts and all(s.startswith(sites.pages) for s in scripts), "主页面模块未从 Pages 子目录加载")


def home_to_run(page, sites, project, run):
    page.locator('a.project-row[href$="#/projects/' + project + '"]').click()
    expect(page.locator(".reader")).to_be_visible()
    expect(page).to_have_url(sites.pages)
    stage(page, "开始模拟")
    page.get_by_label("历史运行").select_option(run)
    assert_run(page, sites, run)


def entry_only(browser, sites):
    """The old redirect reaches the IP's login, so a successful HTTP response alone is insufficient."""
    context = browser.new_context(locale="zh-CN")
    page = new_tab(context)
    try:
        page.goto(sites.pages, wait_until="commit")
        old_login = page.get_by_role("button", name="登录", exact=True)
        new_login = page.get_by_role("button", name=LOGIN, exact=True)
        expect(old_login.or_(new_login)).to_be_visible(timeout=20000)
        require(page.url == sites.pages, f"主标签最终位于 {page.url}，期望 {sites.pages}")
        expect(new_login).to_be_visible()
        modules = page.locator('script[type="module"][src]').evaluate_all("els => els.map(e => e.src)")
        require(modules and all(x.startswith(sites.pages) for x in modules), "页面模块未在 Pages 项目托管")
        return {"canonical": page.url, "modules": len(modules)}
    finally:
        context.close()


def start_auth(page, sites, label=LOGIN):
    with page.expect_popup() as opened:
        page.get_by_role("button", name=label, exact=True).click()
    popup = opened.value
    expect(popup).to_have_url(sites.service + "/auth/workspace")
    expect(page).to_have_url(sites.pages)
    return popup


def authorize(page, sites, credentials=None, label=LOGIN, retain_token=False):
    popup = start_auth(page, sites, label)
    with page.expect_response(
        lambda r: r.url == sites.service + "/api/v1/auth/workspace/token" and r.request.method == "POST"
    ) as exchange:
        if credentials is not None:
            try:
                popup.get_by_label("账号", exact=True).fill(credentials["username"])
                popup.get_by_label("密码", exact=True).fill(credentials["password"])
            except BrowserError:
                raise AssertionError("原站授权窗口未提供可填写的账号与密码") from None
            popup.get_by_role("button", name="登录", exact=True).click()
        else:
            popup.get_by_role("button", name="授权并返回工作台", exact=True).click()
    response = exchange.value
    require(response.status == 200, f"授权兑换 HTTP {response.status}")
    if not popup.is_closed():
        popup.wait_for_event("close")
    expect(page).to_have_url(sites.pages)
    return response.json()["access_token"] if retain_token else None


def assert_run(page, sites, run):
    expect(page.get_by_text("运行标识 " + run, exact=True)).to_be_visible()
    expect(page).to_have_url(sites.pages)


def copy_link(page, sites, label, expected):
    page.bring_to_front()
    page.get_by_role("button", name=label, exact=True).click()
    page.wait_for_function("async value => await navigator.clipboard.readText() === value", arg=expected)
    expect(page).to_have_url(sites.pages)
    return expected


def allow_clipboard(context, sites):
    origin = urlsplit(sites.pages)
    context.grant_permissions(
        ["clipboard-read", "clipboard-write"], origin=origin.scheme + "://" + origin.netloc
    )


def full_read(page, sites, project, run):
    """Check one authorized project, independent full URLs and real file bytes."""
    base = sites.service + "/api/v1/projects/" + project
    assert_run(page, sites, run)
    project_url = copy_link(page, sites, "复制项目链接", sites.share(project))
    run_url = copy_link(page, sites, "复制运行链接", sites.share(project, run))
    assert_run(page, sites, run)
    page.reload()
    assert_run(page, sites, run)
    with page.expect_response(base + "/runs/" + run + "/report") as recorded:
        stage(page, "研判报告")
    sections = recorded.value.json()["content"]["sections"]
    report = page.locator(".report-document")
    expect(report).to_be_visible()
    expect(page).to_have_url(sites.pages)
    page.reload()
    expect(report).to_be_visible()
    options = report.get_by_label("报告章节").locator("option").all_text_contents()
    require(len(options) == 3, "案例报告章节数错误")
    titles = ["".join(option.split("·", 1)[1].split()) for option in options]
    references = report.locator(".research-links")
    material = references.get_by_role("button", name=re.compile("材料")).first
    with page.expect_response(lambda r: r.url.startswith(base + "/evidence/chunks/")) as reference:
        material.click()
    source = report.get_by_label("材料证据")
    expect(source).to_be_visible()
    expect(source.locator(":scope > p")).to_have_text(reference.value.json()["text"])
    with page.expect_response(
        lambda r: r.url.startswith(base + "/runs/" + run + "/report/versions/") and r.url.endswith("/pdf")
    ) as delivered:
        with page.expect_download() as finished:
            report.get_by_role("button", name="导出 PDF").click()
    require(
        delivered.value.ok and bool(delivered.value.request.header_value("authorization")),
        "报告未通过当前标签的授权取得",
    )
    pdf = PdfReader(finished.value.path())
    require(len(pdf.pages) >= 3, "下载件不完整")
    text = "".join("".join(p.extract_text().split()) for p in pdf.pages)
    require(all(t in text for t in titles), "整份 PDF 章节不全")
    for section in sections:
        normalized = "".join(section["text"].split())
        require(bool(normalized) and normalized[:22] in text, "下载的报告缺少章节正文")
    stage(page, "材料来源")
    reader = page.locator(".reader")
    expect(reader).to_be_visible()
    reader.get_by_label("物理页码").fill("7")
    with page.expect_response(
        lambda r: r.url.startswith(base + "/documents/") and r.url.endswith("/pages/7")
    ) as read:
        reader.locator("form button").click()
    stored = read.value.json()
    expect(reader).to_contain_text(stored["text"])
    expect(page).to_have_url(sites.pages)
    with page.expect_response(
        lambda r: r.url.startswith(base + "/documents/") and r.url.endswith("/pdf")
    ) as raw:
        reader.get_by_text(re.compile("查看 PDF|打开 PDF|下载原件|查看原件")).first.click()
    require(
        raw.value.ok and bool(raw.value.request.header_value("authorization")), "材料文件未携带当前标签授权"
    )
    require(hashlib.sha256(raw.value.body()).hexdigest() == PDF_SHA, "材料原件指纹不符")
    preview = page.get_by_role("dialog", name="材料原始 PDF")
    expect(preview).to_be_visible()
    expect(preview.get_by_title("材料 PDF · 第 7 页")).to_have_attribute(
        "src", re.compile(r"^blob:.*#page=7$")
    )
    with page.expect_download() as source_file:
        preview.get_by_role("link", name="下载原始 PDF").click()
    require(hashlib.sha256(source_file.value.path().read_bytes()).hexdigest() == PDF_SHA, "原件下载字节不符")
    preview.get_by_role("button", name="关闭预览").click()
    expect(preview).not_to_be_visible()
    expect(page).to_have_url(sites.pages)
    page.bring_to_front()
    page.go_back()
    expect(report).to_be_visible()
    expect(page).to_have_url(sites.pages)
    page.go_forward()
    expect(reader).to_be_visible()
    expect(page).to_have_url(sites.pages)
    page.reload()
    expect(reader).to_be_visible()
    expect(page).to_have_url(sites.pages)
    return {
        "report_pages": len(pdf.pages),
        "material_page": stored["page"],
        "project_share": project_url,
        "run_share": run_url,
    }


def reusable_session(context, sites, project, run):
    allow_clipboard(context, sites)
    page = new_tab(context)
    open_target(page, sites, sites.share(project, run))
    authorize(page, sites)
    verified = full_read(page, sites, project, run)
    receiver = new_tab(context, PHONE)
    open_target(receiver, sites, verified["project_share"])
    authorize(receiver, sites)
    expect(receiver.get_by_role("button", name="复制项目链接", exact=True)).to_be_visible()
    expect(receiver).to_have_url(sites.pages)
    stage(receiver, "图谱构建")
    expect(receiver.get_by_role("heading", name="材料关系图谱")).to_be_visible()
    page.reload()
    expect(page.locator(".reader")).to_be_visible()
    expect(page).to_have_url(sites.pages)
    return {
        "third_party_cookie_blocked": True,
        "material_page": verified["material_page"],
        "full_report_pages": verified["report_pages"],
        "independent_tabs": True,
    }


def seed_local(sites, db):
    root = Path(__file__).resolve().parents[2]
    command = [
        "uv",
        "run",
        "--frozen",
        "--python",
        "3.12",
        "python",
        str(Path(__file__).with_name("pages_fixtures.py")),
        sites.service,
        str(Path(db).resolve()),
    ]
    result = subprocess.run(
        command,
        cwd=root,
        env={**os.environ, "PYTHONPATH": os.pathsep.join([str(root / "backend"), str(root / "tests")])},
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def cancel_and_retry(page, sites):
    page.evaluate("() => {window.qaOriginalOpen=window.open; window.open=()=>null}")
    page.get_by_role("button", name=LOGIN, exact=True).click()
    expect(page.get_by_role("alert")).to_be_visible()
    page.evaluate("() => {window.open=window.qaOriginalOpen; delete window.qaOriginalOpen}")
    for cancel in ("button", "window"):
        popup = start_auth(page, sites)
        if cancel == "button":
            popup.get_by_role("button", name="取消授权").click()
        else:
            popup.close()
        expect(page.get_by_role("button", name=LOGIN, exact=True)).to_be_enabled()
        expect(page).to_have_url(sites.pages)


def authorized_status(page, url, token, update=None):
    """Use the same CORS, origin, and credentials mode as the actual active tab."""
    return page.evaluate(
        """async ([url, token, update]) => {
        const headers = {Authorization: 'Bearer ' + token};
        const init = {credentials: 'omit', headers};
        if (update) {
          init.method = 'PATCH'; headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(update);
        }
        return (await fetch(url, init)).status;
    }""",
        [url, token, update],
    )


def local(browser, sites, db):
    require(
        urlsplit(sites.pages).hostname != urlsplit(sites.service).hostname, "本地验收必须使用两个不同站点"
    )
    data = seed_local(sites, db)
    allowed, other = data["allowed"], data["other"]
    reader = browser.new_context(locale="zh-CN")
    verify_cookie_policy(reader)
    allow_clipboard(reader, sites)
    page = new_tab(reader)
    open_target(page, sites, sites.share(allowed["project"], allowed["run"]))
    cancel_and_retry(page, sites)
    token = authorize(page, sites, credentials=data["reviewer"], retain_token=True)
    assert_run(page, sites, allowed["run"])
    page.get_by_role("link", name="所有项目").click()
    expect(page.get_by_role("heading", name="项目工作区")).to_be_visible()
    expect(page).to_have_url(sites.pages)
    home_to_run(page, sites, allowed["project"], allowed["run"])
    result = reusable_session(reader, sites, allowed["project"], allowed["run"])
    foreign_run = new_tab(reader)
    open_target(foreign_run, sites, sites.share(allowed["project"], other["run"]))
    wrong_uri = sites.service + "/api/v1/projects/" + allowed["project"] + "/runs/" + other["run"]
    with foreign_run.expect_response(wrong_uri) as missing:
        authorize(foreign_run, sites)
    require(missing.value.status == 404, "未拒绝其他项目的运行标识")
    expect(foreign_run.get_by_role("alert")).to_be_visible()
    expect(foreign_run.get_by_text(re.compile("^运行标识 "))).to_have_count(0)
    expect(foreign_run).to_have_url(sites.pages)
    foreign_run.close()
    protected = sites.service + "/api/v1/projects/" + other["project"]
    denied = []
    for path in (
        "/runs/" + other["run"],
        "/documents/" + other["doc"] + "/pdf",
        "/runs/" + other["run"] + "/report/versions/" + other["version"] + "/pdf",
    ):
        denied.append(authorized_status(page, protected + path, token))
    change = authorized_status(
        page, sites.service + "/api/v1/projects/" + allowed["project"], token, {"name": "不应写入"}
    )
    require(denied == [404, 404, 404] and change == 403, "本地只读/跨项目授权不符")
    page.get_by_role("button", name="退出登录").click()
    expect(page.get_by_role("button", name=LOGIN, exact=True)).to_be_visible()
    require(
        authorized_status(page, sites.service + "/api/v1/auth/me", token) == 401, "已退出的标签会话仍有效"
    )
    reader.close()
    visitor = browser.new_context(locale="zh-CN")
    verify_cookie_policy(visitor)
    first = new_tab(visitor)
    first.goto(sites.service + "/health")
    old = first.evaluate("""async () => {
      await fetch('/api/v1/auth/demo/visitor',{method:'POST'});
      const r = await fetch('/api/v1/auth/demo',{method:'POST',headers:{'Content-Type':'application/json'},
                                                body:JSON.stringify({role:'reviewer'})}); return await r.json();
    }""")
    guest = new_tab(visitor, PHONE)
    open_target(guest, sites)
    authorize(guest, sites, label="以分析员体验")
    assert_run(guest, sites, old["run_id"])
    expect(guest.get_by_role("button", name="启动新的推演")).to_be_visible()
    visitor.close()
    isolated = browser.new_context(locale="zh-CN")
    fresh = new_tab(isolated)
    open_target(fresh, sites)
    authorize(fresh, sites, label="以复核员体验")
    expect(fresh.get_by_text(re.compile(r"^运行标识 [a-f0-9]{32}$"))).to_be_visible()
    require(
        old["run_id"] not in fresh.get_by_text(re.compile(r"^运行标识 ")).inner_text(),
        "两个访客进入了同一运行",
    )
    isolated.close()
    return {
        **result,
        "typed_login": True,
        "canceled_then_retried": True,
        "same_private_run_after_role_change": True,
        "different_new_visitor": True,
        "cross_project_and_files": denied,
        "reviewer_write": change,
        "revoked_status": 401,
    }


def public_stage(browser, phase):
    """Read the three operator-controlled rollout checkpoints without creating any users."""
    sites = Sites(PAGES, SERVICE)
    context = browser.new_context(locale="zh-CN")
    page = new_tab(context)
    health = page.request.get(SERVICE + "/health")
    require(health.ok, "原站健康检查失败")
    config = page.request.get(SERVICE + "/api/v1/auth/workspace/config")
    require(config.ok and config.json()["redirect_uri"] == PAGES, "授权配置未指向精确 Pages 项目")
    entry = page.request.get(SERVICE + "/", max_redirects=0)
    if phase == "cutover":
        require(
            entry.status == 302 and entry.headers.get("location") == PAGES + "?entry=legacy",
            "旧首页的 302 目的地错误",
        )
        open_target(page, sites, SERVICE + "/")
        expect(page.get_by_role("button", name=LOGIN, exact=True)).to_be_visible()
    else:
        require(entry.status == 200, "旧业务首页提前切换")
        page.goto(PAGES, wait_until="commit")
        if phase == "backend":
            expect(page).to_have_url(SERVICE + "/", timeout=20000)
        else:
            open_target(page, sites)
            expect(page.get_by_role("button", name=LOGIN, exact=True)).to_be_visible()
    original = new_tab(context)
    original.goto(SERVICE + "/auth/workspace")
    expect(original).to_have_url(SERVICE + "/auth/workspace")
    require(original.request.get(SERVICE + "/api/v1/auth/me").status == 401, "匿名 API 状态错误")
    context.close()
    return {"phase": phase, "health": health.status, "ip_entry_status": entry.status, "anonymous_me": 401}


def public_reader(browser, credentials, legacy=True):
    sites = Sites(PAGES, SERVICE)
    context = browser.new_context(locale="zh-CN")
    allow_clipboard(context, sites)
    try:
        verify_cookie_policy(context)
        home = new_tab(context)
        open_target(home, sites)
        authorize(home, sites, credentials=credentials)
        expect(home.get_by_role("heading", name="项目工作区")).to_be_visible()
        expect(home).to_have_url(PAGES)
        home_to_run(home, sites, *AUTHORIZED)

        statuses = {}
        project, run = REQUESTED
        entries = [("pages_share", DESKTOP, sites.share(project, run))]
        if legacy:
            entries += [
                ("desktop_original", DESKTOP, sites.original(project, run)),
                ("phone_original", PHONE, sites.original(project, run)),
            ]
        for name, size, url in entries:
            selected = new_tab(context, size)
            open_target(selected, sites, url)
            persisted = selected.evaluate(
                """([p,r]) => JSON.stringify(history.state).includes(p) &&
                    JSON.stringify(history.state).includes(r)""",
                [project, run],
            )
            require(persisted, "消费片段后标签的导航状态缺少用户指定的项目或运行")
            with selected.expect_response(SERVICE + "/api/v1/projects/" + project) as access:
                authorize(selected, sites)
            statuses[name] = access.value.status
            if access.value.status == 404:
                expect(selected.get_by_role("alert")).to_be_visible()
                expect(selected.get_by_text("运行标识 " + run, exact=True)).to_have_count(0)
            else:
                require(access.value.status == 200, "指定项目的实际授权状态异常")
                assert_run(selected, sites, run)
            expect(selected).to_have_url(PAGES)
            selected.close()
        require(len(set(statuses.values())) == 1, "同一正式账号在不同入口收到不同权限判定")
        authorized = reusable_session(context, sites, *AUTHORIZED)
        if legacy:
            known, historical = AUTHORIZED
            for target in (sites.service + "/#/projects/" + known, sites.original(known, historical)):
                tab = new_tab(context)
                open_target(tab, sites, target)
                authorize(tab, sites)
                if "/runs/" in target:
                    assert_run(tab, sites, historical)
                else:
                    expect(tab.locator(".reader")).to_be_visible()
                    copy_link(tab, sites, "复制项目链接", sites.share(known))
                tab.close()
        home.get_by_role("button", name="退出登录").click()
        expect(home.get_by_role("button", name=LOGIN, exact=True)).to_be_visible()
        return {
            **authorized,
            "requested_project_status": statuses,
            "authorized_old_ip_project_and_run": legacy,
        }
    finally:
        context.close()


def verify_public_visitor(existing_visitor, old_fragment):
    """Continue an operator's own pre-upgrade browser and compare its original project and run."""
    sites = Sites(PAGES, SERVICE)
    _, project, _, run = old_fragment.strip("/").split("/")
    verify_cookie_policy(existing_visitor)
    guest = new_tab(existing_visitor, PHONE)
    open_target(guest, sites)
    authorize(guest, sites, label="以分析员体验")
    assert_run(guest, sites, run)
    expect(guest.get_by_role("button", name="启动新的推演")).to_be_visible()
    allow_clipboard(existing_visitor, sites)
    copy_link(guest, sites, "复制项目链接", sites.share(project))
    copy_link(guest, sites, "复制运行链接", sites.share(project, run))
    return {
        "same_project": True,
        "same_run": True,
        "role": "analyst",
        "canonical": guest.url,
        "viewport": PHONE,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--entry-only", action="store_true", help="独立核对主标签最终地址及业务工件")
    target.add_argument("--local-db", help="已启动的隔离 API 使用的本地 SQLite 文件")
    target.add_argument("--public-stage", choices=("backend", "pages", "cutover"))
    target.add_argument("--public-reviewer", action="store_true", help="交互输入获授权的正式复核员账号和口令")
    target.add_argument(
        "--public-reviewer-stdin",
        action="store_true",
        help="从标准输入读取受控账号的 JSON，验证公网入口及该账号的实际授权",
    )
    parser.add_argument(
        "--pages-only", action="store_true", help="公网阶段二在旧 IP 入口切换前复核 Pages 业务"
    )
    parser.add_argument("--pages", default=PAGES)
    parser.add_argument("--service", default=SERVICE)
    parser.add_argument("--channel")
    args = parser.parse_args()
    if args.pages_only and not (args.public_reviewer or args.public_reviewer_stdin):
        parser.error("--pages-only 需与正式复核员入口同用")
    sites = Sites(args.pages.rstrip("/") + "/", args.service.rstrip("/"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel)
        if args.entry_only:
            result = entry_only(browser, sites)
        elif args.local_db:
            result = local(browser, sites, args.local_db)
        elif args.public_stage:
            result = public_stage(browser, args.public_stage)
        else:
            account = (
                json.load(sys.stdin)
                if args.public_reviewer_stdin
                else {"username": input("复核员账号：").strip(), "password": getpass("复核员口令：")}
            )
            result = public_reader(browser, account, legacy=not args.pages_only)
        print(
            json.dumps(
                {
                    "browser": browser.version,
                    "tested_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds"),
                    **result,
                },
                ensure_ascii=False,
            )
        )
        browser.close()


if __name__ == "__main__":
    main()
