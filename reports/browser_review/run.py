# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright==1.58.0"]
# ///
"""Run one acceptance case in a fresh Chromium context against a live app."""
import argparse
import json

from playwright.sync_api import sync_playwright

from common import login_demo
import feed
import graph


def main():
    cases = {"feed": feed.check, "feed-failure": feed.race_and_failure, "graph": graph.check}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=cases)
    parser.add_argument("--base", required=True)
    parser.add_argument("--width", type=int, choices=(390, 1440), default=1440)
    parser.add_argument("--channel", help="Chrome 安装版使用 chrome，省略使用 Playwright Chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel)
        context = browser.new_context(viewport={"width": args.width, "height": 844 if args.width == 390 else 900}, locale="zh-CN")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        run = login_demo(page, args.base, role="分析员" if args.case == "feed-failure" else "复核员")
        result = cases[args.case](page, run)
        if errors:
            raise AssertionError("浏览器异常：" + "、".join(errors))
        print(json.dumps({"browser": browser.version, "viewport": page.viewport_size, "case": args.case, **result}, ensure_ascii=False))
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
