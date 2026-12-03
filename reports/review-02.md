# 02 可启动骨架与合并门禁

独立验收角色为 EchoSim Acceptance。规约提交 `46530c2ac3e25b97ab3809f9e87d7a8ff34359a8`，最终受测实现 `69cfa6aa60faa7c79eee61f7edb608c0c73c8e4f`。在两个独立 detached 工作树先后测试初始候选 `c09d530` 和修复候选 `69cfa6a`。最终复测从干净检出启动，使用 Docker 29.9.2、Compose 5.6.1、独立命名卷、回环端口 19484 和 Chromium。

| 场景 | 操作与通过判据 | 实际观察 |
|---|---|---|
| BOOT-001 | 按 README 复制配置，执行 `make up`，真实浏览器打开首页，再从无凭证客户端请求健康接口。 | 新建卷和容器进入 Healthy；浏览器取得 HTTP 200，显示“舆情推演工作台”和“服务已连接”。`/health` 返回 200，service 为 echosim-mf，status 和 database 均为 ok。 |
| BOOT-002 | 在验收卷的 runtime_meta 写入标记，依次执行 `make down`、`make up`，再从容器内 SQLite 查询。 | 重建后标记仍为 `69cfa6a-persistence`，健康接口回到 200。初始候选上的独立重启也保留了当次标记。 |
| BOOT-003 | 取健康响应头 X-Request-ID，查容器原始 JSON 日志。 | 最终容器请求 `902d9ba839664374bf5792045ee4f7a9` 与一条 HTTP 记录关联，方法 GET、路径 /health、状态 200、耗时 1.7 毫秒。 |
| BOOT-004 | 仅在独立卷依次重命名 runtime_meta 表和 value 列；每次请求后复原。断言 503、同请求号的实际故障原因、复原后 200。 | 首次候选的两类故障都只写 SQLITE_ERROR。退回后，修复候选分别写 missing_schema_table、missing_schema_column；对外返回相同的 unavailable 状态，结构复原后两次均回到 200。 |
| BOOT-005 | 查 GitHub 实际 main 保护和 PR 检查名称，核对结论、提交和 job 链接。 | main 启用 strict、管理员同受保护，要求 PR 和两个命名检查。最终修复的两项都通过。[质量检查](https://github.com/sutu1023/echosim-mf/actions/runs/47094629004/job/144212205966) · [安全检查](https://github.com/sutu1023/echosim-mf/actions/runs/47094629004/job/144212206873) |
| BOOT-006 | 在同一 PR 核对首次失败和修复后的同一真实断言，检查缺陷时能否合入。 | 初次非草稿 PR 的合并状态为 BLOCKED，质量检查中 `test_request_id_links_json_log` 触发 `KeyError: 'x-request-id'`，安全检查通过。修正后同一测试通过，PR 状态在该 head 为 CLEAN。[PR 1](https://github.com/sutu1023/echosim-mf/pull/1) · [远端红例](https://github.com/sutu1023/echosim-mf/actions/runs/47093995569) · [首个绿例](https://github.com/sutu1023/echosim-mf/actions/runs/47094233599) |

## 两次故障与复测依据

1. **请求关联缺失。** 对 `7643d35f283c22d35251c4e3f4d6d647cf44206c` 和 `c09d530ef2afe9f7f97b571f48f0d86314412fb7` 分别运行 `uv run --frozen --python 3.12 pytest -q tests/test_runtime.py::test_request_id_links_json_log`。前者退出 1、响应缺头，后者退出 0、1 passed。两个提交中该测试文件无差异。远端出现同一断言结果。
2. **已通过 CI 的候选依然有诊断缺口。** 对 `c09d530` 的容器在数据库中注入缺表、缺列故障，服务端请求号 `8f93f42ee47848079d2fa87b92ef41ef` 和 `266bfd9e30ce4c2d8b6cde22c4b76440` 对应的具体原因均缺失。修复后在 `69cfa6a` 上重复同一组故障，请求号 `f52d353f2c184c329650098ba1c5d82c` 与 `47fd2a28060e48fbb04bbf10769a2dcb` 分别关联到不同的脱敏原因。新回归 `uv run --frozen --python 3.12 pytest -q tests/test_runtime.py -k diagnosable` 得到 2 passed。

## 复跑入口

在干净检出的最终提交下运行以下命令。端口和 Compose 项目标识可换成专用空闲值。

```sh
cp .env.example .env
export COMPOSE_PROJECT_NAME=echosim-mf-qa02-final ECHOSIM_PORT=19484
make up
curl -i http://127.0.0.1:19484/health
docker compose logs --no-log-prefix app
uv run --frozen --python 3.12 pytest -q tests/test_runtime.py
make check
make check-security
gh api repos/sutu1023/echosim-mf/branches/main/protection --jq '{strict:.required_status_checks.strict,checks:.required_status_checks.contexts,admins:.enforce_admins.enabled,pr:(.required_pull_request_reviews!=null)}'
gh run view 47093995569 --repo sutu1023/echosim-mf --log-failed
gh run view 47094233599 --repo sutu1023/echosim-mf --json headSha,conclusion,jobs
gh run view 47094629004 --repo sutu1023/echosim-mf --json headSha,conclusion,jobs
make down
```

在验收专用卷内，通过 `docker compose exec -T app python` 打开 `/var/lib/echosim/echosim.sqlite3`。缺表可用 `ALTER TABLE runtime_meta RENAME TO qa_runtime` 复现，缺列可用 `ALTER TABLE runtime_meta RENAME COLUMN value TO qa_value` 复现。每次查询健康接口并核对同一请求的日志后，立刻反向改名。重启验证使用同一份 SQLite，将标记插入 runtime_meta，重启后按 name 读取。

最终 `make check` 退出 0，含 Vue 类型与构建、5 项 pytest、3 项 OpenSpec 校验。 `make check-security` 首次遇到 npm 公共安全审计服务 TLS 断连并退出非零；连接恢复后原命令退出 0，密钥扫描、npm 和 Python 审计通过。测试运行时提示 Starlette 的 httpx 测试客户端弃用警告。02 的全部六个场景通过。
