"""Seed two independently scoped recorded projects in a disposable local API."""

from contextlib import redirect_stdout
import json
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from echosim.access import provision_user
from echosim.db import connect
from echosim.demo_template import install, read_template
from echosim.simulation import work_once
from test_expanded_workflow import ExpandedModel


def seed(service, db):
    if urlsplit(service).hostname not in {"127.0.0.1", "localhost", "::1"} or not db.is_file():
        raise ValueError("本地造数须指向已启动的隔离 API 和临时数据库")
    accounts = {}
    for role, label in [("analyst", "验收分析员"), ("reviewer", "验收复核员")]:
        name, password = role + "-" + uuid4().hex, secrets.token_urlsafe(24)
        uid = provision_user(db, name, label, role, password)
        accounts[role] = {"username": name, "password": password, "id": uid}
    sample = read_template()
    with httpx.Client(base_url=service.rstrip("/") + "/api/v1/", trust_env=False) as client:
        analyst = accounts["analyst"]
        client.post("auth/login", json={k: analyst[k] for k in ("username", "password")}).raise_for_status()
        for key, title in (("allowed", "历史工作区甲"), ("other", "历史工作区乙")):
            created = client.post("projects", json={"name": title})
            created.raise_for_status()
            project = created.json()["id"]
            with connect(db) as conn:
                conn.execute("BEGIN IMMEDIATE")
                run = install(conn, project, analyst["id"], sample)
            uri = f"projects/{project}"
            if key == "allowed":
                client.post(
                    uri + "/reviewers", json={"username": accounts["reviewer"]["username"]}
                ).raise_for_status()
                # The shared recorded run must not also be the default/latest analysis.
                envs = client.get(uri + "/environments")
                envs.raise_for_status()
                quick = next(item for item in envs.json() if item["profile"] == "quick")
                latest = client.post(
                    uri + "/runs", json={"environment_id": quick["id"], "idempotency_key": uuid4().hex}
                )
                latest.raise_for_status()
                model = ExpandedModel()
                with redirect_stdout(sys.stderr):
                    for _ in range(quick["total_steps"]):
                        if not work_once(db, model, "pages-review"):
                            raise RuntimeError("隔离库未执行快速运行")
                checked = client.get(uri + "/runs/" + latest.json()["run_id"])
                checked.raise_for_status()
                if checked.json()["status"] != "completed":
                    raise RuntimeError("快速运行未完成")
            docs = client.get(uri + "/documents")
            docs.raise_for_status()
            report = client.get(uri + "/runs/" + run + "/report")
            report.raise_for_status()
            accounts[key] = {
                "project": project,
                "run": run,
                "title": title,
                "doc": docs.json()[0]["id"],
                "version": report.json()["version_id"],
            }
        client.post("auth/logout").raise_for_status()
    reviewer = {field: accounts["reviewer"][field] for field in ("username", "password")}
    return {"allowed": accounts["allowed"], "other": accounts["other"], "reviewer": reviewer}


if __name__ == "__main__":
    # The parent accepts this via a private subprocess pipe and never logs it.
    json.dump(seed(sys.argv[1], Path(sys.argv[2])), sys.stdout)
