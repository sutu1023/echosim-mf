"""Drive baked original and Pages UI on the same independent demo quota."""
import argparse
import functools
import http.server
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from loopback import Provider, Service, api_port, feedback
from playwright.sync_api import expect, sync_playwright


def number(n):
    grouping = f"{n:,}".split(",")
    return re.compile(r"(?<!\d)" + r"[,，\s]?".join(grouping) + r"(?!\d)")


class SilentStatic(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def check_large(browser, api, provider, login_demo, claims):
    context = browser.new_context(locale="zh-CN")
    try:
        page = context.new_page()
        source = login_demo(page, api.origin, role="分析员")
        project, run = source.removeprefix(api.origin).split("/runs/")
        with api.client() as visitor:
            for cookie in context.cookies(api.origin):
                visitor.cookies.set(cookie["name"], cookie["value"], domain=cookie["domain"], path=cookie["path"])
            for value in claims:
                provider.schedule(usage=value)
                assert feedback(visitor, project, run).status_code == 201
            response = visitor.get(project)
            response.raise_for_status()
            total = sum(claims)
            assert f'"used":{total}' in response.text
            assert response.json()["demo_token_quota"]["used"] == total
            assert len(visitor.get(f"{project}/runs/{run}/replay").json()["events"]) == 320
        page.reload()
        summary = page.locator(".quota-summary")
        expect(summary).to_contain_text("剩余 0 / 800,000")
        expect(summary).to_contain_text("已用超过体验总额")
        print("ACC-014/015 exact JSON", total, "and honest display past JavaScript safe integer range")
    finally:
        context.close()


def run(tree):
    tree = tree.resolve()
    sys.path.insert(0, str(tree / "reports/browser_review"))
    from common import login_demo, stage
    from pages_workspace import Sites, authorize, open_target
    provider = Provider()
    try:
        with TemporaryDirectory(prefix="quota-web-") as tmp:
            api = Service(tree, tmp, provider, api_port())
            root = Path(tmp) / "site"
            root.mkdir()
            (root/"echosim-mf").symlink_to(tree / "frontend/dist-pages", target_is_directory=True)
            handler = functools.partial(SilentStatic, directory=root)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            site_url = f"http://localhost:{server.server_port}/echosim-mf/"
            api.env["ECHOSIM_PAGES_URL"] = site_url
            sites = Sites(site_url, api.origin)
            for cmd in ("build", "build:pages"):
                subprocess.run(["npm", "--prefix", "frontend", "run", cmd], cwd=tree,
                               env={**api.env, "VITE_API_ORIGIN": api.origin}, check=True, stdout=subprocess.DEVNULL)
            static = threading.Thread(target=server.serve_forever, daemon=True)
            static.start()
            try:
                with api.serve(), sync_playwright() as play:
                    browser = play.chromium.launch(channel="chrome")
                    context = browser.new_context(locale="zh-CN", viewport={"width":1440, "height":900})
                    page, pages = context.new_page(), context.new_page()
                    src = login_demo(page, api.origin, role="分析员")
                    project, sample = src.removeprefix(api.origin).split("/runs/")
                    stage(page, "开始模拟")
                    body = page.locator("body")
                    expect(body).to_contain_text(number(800000))
                    envs = page.request.get(api.origin + project + "/environments").json()
                    ids = {item["profile"]:item["id"] for item in envs}
                    chooser = page.get_by_label("环境快照")
                    chooser.select_option(ids["full"])
                    expect(body).to_contain_text(number(672000))
                    chooser.select_option(ids["quick"])
                    expect(body).to_contain_text(number(16800))
                    # Open the same registered browser identity via the ordinary popup grant.
                    open_target(pages, sites, sites.share(project.rsplit("/", 1)[-1], sample))
                    authorize(pages, sites)
                    expect(pages.locator("body")).to_contain_text(number(800000))
                    with api.client() as visitor:
                        for cookie in context.cookies(api.origin):
                            visitor.cookies.set(cookie["name"], cookie["value"], domain=cookie["domain"], path=cookie["path"])
                        provider.schedule(usage=790000)
                        assert feedback(visitor, project, sample).status_code == 201
                    page.reload()
                    stage(page, "开始模拟")
                    chooser.select_option(ids["quick"])
                    expect(body).to_contain_text(number(10000))
                    expect(body).to_contain_text(re.compile("中途|中断|检查点"))
                    pages.reload()
                    expect(pages.locator("body")).to_contain_text(number(10000))
                    with page.expect_response(lambda r: r.url.endswith(project+"/runs") and r.request.method == "POST") as response:
                        page.get_by_role("button", name="启动新的推演").click()
                    assert response.value.status == 202
                    provider.schedule(usage=10000)
                    api.worker()
                    time.sleep(.8)
                    count = len(provider.receipts)
                    api.worker()
                    assert len(provider.receipts) == count
                    expect(body).to_contain_text(re.compile(r"1\s*/\s*8"), timeout=12000)
                    expect(body).to_contain_text("运行失败", timeout=12000)
                    expect(body).to_contain_text(number(14700))
                    expect(page.get_by_role("button", name="从检查点重试")).to_be_disabled()
                    expect(page.get_by_role("button", name="启动新的推演")).to_be_disabled()
                    expect(body).to_contain_text(re.compile("额度|余额"))
                    details = [line for line in body.inner_text().splitlines() if re.search("额度|余额|预计|估算|中途|剩余|运行失败|检查点", line)]
                    print("Chrome", browser.version, "原站和 Pages 从 800,000 读到 10,000。页面估算 672,000、16,800、14,700。", " / ".join(details))
                    check_large(browser, api, provider, login_demo, [(1 << 53) + 1])
                    check_large(browser, api, provider, login_demo, [41, (1 << 63) - 1])
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()
                static.join()
    finally:
        provider.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=Path.cwd())
    options = parser.parse_args()
    run(options.candidate)
