# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.58.0", "pypdf==7.2.0"]
# ///
"""Run one acceptance case in a fresh Chromium context against a live app."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from common import login_demo, stage
import active_run
import feed
import graph
import workspace


def main():
    cases = {"feed": feed.check, "feed-failure": feed.race_and_failure, "graph": graph.check,
             "workspace": workspace.check, "opening": workspace.opening,
             "history": workspace.history, "projects": workspace.project_list, "states": active_run.check}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=cases)
    parser.add_argument("--base", required=True)
    parser.add_argument("--width", type=int, choices=(390, 1440), default=1440)
    parser.add_argument("--channel", help="Chrome 安装版使用 chrome，省略使用 Playwright Chromium")
    parser.add_argument("--local-db", help="projects、states 场景使用的独立临时库")
    parser.add_argument("--screenshot-dir", type=Path, help="保存验收所用视口的界面截图")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel)
        context = browser.new_context(viewport={"width": args.width, "height": 844 if args.width == 390 else 900},
                                      has_touch=args.width == 390 and args.case == "graph", locale="zh-CN")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        if args.case == "projects":
            result = workspace.project_list(page, args.base, args.local_db)
        else:
            role = "分析员" if args.case in {"feed-failure", "history", "states"} else "复核员"
            run = login_demo(page, args.base, role=role)
            result = active_run.check(page, run, args.local_db) if args.case == "states" else cases[args.case](page, run)
        if args.screenshot_dir and args.case in {"workspace", "graph"}:
            stage(page, "开始模拟" if args.case == "workspace" else "图谱构建")
            subject = page.locator(".event-panel article" if args.case == "workspace" else ".network-map svg")
            subject.first.wait_for()
            args.screenshot_dir.mkdir(parents=True, exist_ok=True)
            prefix = args.screenshot_dir / f"{args.case}-{args.width}"
            page.evaluate("() => {window.scrollTo(0,0); document.querySelector('.work-main').scrollTo(0,0)}")
            page.screenshot(path=str(prefix) + "-overview.png")
            subject.first.scroll_into_view_if_needed()
            page.screenshot(path=str(prefix) + "-detail.png")
        if errors:
            raise AssertionError("浏览器异常：" + "、".join(errors))
        print(json.dumps({"browser": browser.version, "viewport": page.viewport_size, "case": args.case, **result}, ensure_ascii=False))
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
