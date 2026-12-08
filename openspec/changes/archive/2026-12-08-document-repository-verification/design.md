# Design

## Context

Make 已有 `web`、`test`、`check` 和 `check-security` 目标。GitHub Actions 此外会启动独立 API 进程并在 Chrome 中运行工作台场景。独立评审、三类风险记录及性能基准已有各自的文件。过往发布材料与验收导航仍链接根 README 的四个中文章节。

## Goals / Non-Goals

README 供第一次检出仓库的开发者找到运行、验证和维护入口。维护人员直接在负责操作、用例或历史观察的原文件更新细节。

## Decisions

| 内容 | 文件与职责 |
|---|---|
| 规则 | `AGENTS.md` 汇总三角色、七类核查并链接 `docs/rules/` 的 `product.md`、`backend.md`、`security.md`、`testing.md`、`operations.md`。 |
| 测试 | 指向实际用例，例如后端 `tests/test_graph.py`、前端 `frontend/tests/graph_layout.test.mjs`、浏览器入口 `reports/browser_review/run.py` 及其 `graph.py` 场景。 |
| 评审 | `docs/acceptance.md` 汇总里程碑，链接到形如 `reports/review-17.md` 的独立评审，以受测提交核对证据。 |
| 三查 | 并发、事务、权限分别对应 `reports/risk-concurrency.md`、`reports/risk-transaction.md`、`reports/risk-authz.md`，其中给出复跑用例及实际观察。 |
| 压测 | `reports/bench_state.py` 负责施加负载，`reports/bench.md` 保存方法、环境、参数与结果。 |
| 验证命令编排 | `Makefile` 定义本地目标，`.github/workflows/checks.yml` 定义 CI 顺序及额外的浏览器检查。 |
| README | 根 `README.md` 维护产品用途、体验链接、快速开始、仓库结构、命令速查和上述入口，以实际文件链接支持读者查阅。 |

账号管理、模型配置涉及的部署步骤及备份恢复详述放在 `ops/README.md`，案例准备在 `fixtures/README.md`，验收条件、专项命令及证据导航在 `docs/acceptance.md`。首页保留已被引用的四个原标题或等效显式锚点，使用相对链接转至完整说明。

在命令旁写明从仓库根目录运行、运行时依赖、是否需要服务、浏览器或授权身份。列出 Make 目标、严格校验与浏览器示例，压测沿用脚本的默认 20 并发 60 秒并说明项目、运行与复核员等参数。保留既有 CI 工作流和已有证据的提交与时间。

## Risks / Trade-offs

- 锚点失效时，读者容易落到首页顶部。用已被引用的四个原始 URL 片段检查目标和下一步说明，并校验改动文档中的相对路径。
- 浏览器与压测都依赖正在运行的服务。以实际脚本参数和 CI 配置核对前置条件，按本次真实执行的环境与结果登记验证证据。
