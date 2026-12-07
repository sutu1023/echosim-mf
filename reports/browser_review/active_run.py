"""Advance a single isolated run, observe its checkpoint and retry through the UI."""
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

from playwright.sync_api import expect

from common import get_json, login_demo, require


def check(page, recorded, database):
    require(urlsplit(recorded).hostname in {"127.0.0.1", "localhost", "::1"} and database,
            "运行状态复核须指定独立回环实例的 --local-db")
    path = Path(database).resolve()
    app = path.parent if (path.parent / "backend/echosim").is_dir() else Path(__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(str(app / d) for d in ("backend", "tests")),
           "ECHOSIM_DB_PATH": str(path)}
    for name in ("LLM_API_KEY", "LLM_MODEL_NAME", "LLM_BASE_URL"):
        env.pop(name, None)
    worker = """
import sys
from echosim.db import database_path
from echosim.model import ChatModel
from echosim.simulation import work_once
from test_expanded_workflow import ExpandedModel
model = ExpandedModel() if sys.argv[1] == 'success' else ChatModel()
assert work_once(database_path(), model, 'independent-ui-review')
"""
    project = recorded.rsplit("/runs/", 1)[0]
    envs = get_json(page, project + "/environments")
    selected = next((e for e in envs if e.get("profile") == "quick"), envs[0])
    page.get_by_label("环境快照").select_option(selected["id"])
    with page.expect_response(lambda r: r.url == project + "/runs" and r.request.method == "POST") as submission:
        page.get_by_role("button", name="启动新的推演").click()
    require(submission.value.status == 202, "启动未受理")
    record = submission.value.json()
    run = project + "/runs/" + record["run_id"]
    route = recorded.split("/api/v1")[0] + "/#" + urlsplit(run).path.split("/api/v1")[1]
    panel = page.locator(".scenario-box")
    expect(panel).to_contain_text("已排队")
    for mode, status in (("success", "运行中"), ("unconfigured", "运行失败")):
        subprocess.run(["uv", "run", "--no-sync", "--python", "3.12", "python", "-c", worker, mode],
                       env=env, cwd=Path(__file__).resolve().parents[2], capture_output=True, check=True)
        expect(panel).to_contain_text(status, timeout=8000)
        expect(panel.get_by_role("progressbar")).to_have_attribute("value", "1")
    prefix = get_json(page, run + "/events")
    base = recorded.split("/api/v1")[0]
    for role in ("复核员", "分析员"):
        page.get_by_role("button", name="退出登录").click()
        require(login_demo(page, base, role=role) == recorded, "重新登录后演示运行改变")
        page.goto(route)
        expect(panel).to_contain_text(record["run_id"])
        retry = panel.get_by_role("button", name="从检查点重试")
        if role == "复核员":
            expect(retry).to_have_count(0)
        else:
            retry.click()
            expect(panel).to_contain_text("已排队")
    require(get_json(page, run + "/events") == prefix and len(prefix) == 1, "重试改变了既有事件")
    return {"total_decisions": record["total_steps"], "persisted_steps": 1,
            "ui_statuses": ["queued", "running", "failed", "queued"], "reviewer_retry": False}
