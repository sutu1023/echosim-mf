# 03 项目会话与授权独立验收

规约提交为 `0e79254`。EchoSim Acceptance 在独立 detached 工作树测试原始实现 `31bc731d49238774db6f007edd32b11e87ec212f` 和修复提交 `c38a4798f6112e4aaef73e4205898a61deafdc3f`。测试使用隔离命名卷、回环端口 19485、三个浏览器上下文、两个分析员和一个复核员。测试后关闭该 Compose 项目并移除验收临时卷。

## 审核与修复

初验从原提交干净检出执行 `make check` 和 `make up`。两条命令退出 2，Vite 在 `frontend/src/ProjectPage.vue:75` 编译多语句点击表达式时报 `Unexpected token, expected ","`。单跑后端授权用例有 3 项通过，但用户当时无法启动前端。开发将模板表达式提取为具名处理函数后，复跑同一组命令均退出 0，镜像健康，Vue 构建处理 21 个模块，后端 8 个测试通过，OpenSpec 4 项严格校验通过。`make check-security` 退出 0。

## 从页面和 HTTP 入口复测

| 场景 | 操作和判据 | 实际结果 |
|---|---|---|
| ACC-001 | 分析员在浏览器登录、新建项目、刷新，检查授权列表和详情指向同一项目。 | 创建后和刷新后的 ID 均为 `1d40f03f642e4c8fafa25be2c9a2d122`。详情和列表包含同一名字，角色为 analyst。 |
| ACC-002 | 分析员从页面授权复核员，复核员从独立浏览器打开项目。 | 只出现获授权的一个项目；详情显示“只读复核员”，无修改名称按钮。 |
| ACC-003 | 匿名访问项目列表、新建项目，分析员从页面退出后单独重放旧会话请求。 | 三项均为 401，旧会话请求号 `da0a2110b4e54e539e3bba347f0cc84f` 在审计中为 unauthenticated。 |
| ACC-004 | 复核员绕过页面，从已授权会话直接 PATCH 项目名字。 | 返回 403，项目名称仍为原值；请求号和拒绝决定可查。 |
| ACC-005 | 乙项目分析员直接读取和修改甲项目，并对不存在的同类型 ID 进行相同请求。 | 每一对均为相同 404 及相同错误体。乙的列表仅含乙的项目，甲项目保持原名称。 |
| ACC-006 | 从真实登录页输入错误口令，同时测试错误密码接口。 | 页面显示“账号或密码不正确。”，新上下文持有零个 Cookie，接口 401。日志扫描未命中本轮生成的任何账号口令、错误口令和会话值。 |

权限风险的脚本、判据及审计记录见 [权限三查](risk-authz.md)。选定提交可按以下命令复跑。

```sh
openspec validate add-project-access --strict
uv run --frozen --python 3.12 pytest -q tests/test_access.py
make check
make check-security
```

归档后的主规约可用 `openspec validate --all --strict` 校验。六个 ACC 场景通过。
