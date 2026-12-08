# EchoSim 验收导航

## 用户与演示场景

高校舆情分析员用背景材料设置假设公告，在短帖和论坛两个模拟平台观察群体反应。获授权的复核员可查阅结果和证据。用户最终验收的对象是可从公网重新运行的项目。

输入为 25 页的《武汉大学品牌声誉深度分析报告》，大小 2,893,754 字节，SHA-256 为 `96b600dde44afaf041ed2d9f9265843517e069b104c603080664934c2f63e877`。问题固定为“如果武汉大学发布了对肖某某处分的撤销公告，大众舆情走向会怎么样”。该公告作为假设注入。原始材料、模拟发言及分析模型的归纳在界面分别标识。[参考 Demo](https://666ghj.github.io/mirofish-demo/) · [案例 PDF](https://666ghj.github.io/mirofish-demo/demo/武汉大学品牌声誉深度分析报告.pdf) · [参考源码](https://github.com/666ghj/MiroFish/tree/7657031ac01184afe2cb220f5ee3545573b5e843)

五个可观察的步骤依次为图谱构建、环境搭建、开始模拟、报告生成、深度互动。真实输入经授权检索进入角色、事件及带引用的报告，读者可从报告打开材料页码和运行事件。LLM、智能体、RAG、业务技能、MCP 在此路径分别产生可检查的输入输出或调用记录。

上游各步所调用的服务、可复用的设计思路及对应 change 见[参考仓库拆解](mirofish-reference.md)。

## 从图谱到报告

1. 在「图谱构建」观察材料分批处理进度。先从概览选择实体，或按名称、别名、类型定位，再翻阅每批最多 8 个邻居。用同一对端点的不同材料关系核对各自摘要、物理页和原文。
2. 在「环境搭建」选择快速或完整配置。完整环境包含六类共 50 个角色，两个平台各 40 轮、每轮每平台 4 个决策，共 320 次。快速环境每类选一位角色，按 2 轮、每轮每平台 2 个决策运行，共 8 次。既有快照按保存的角色、轮数和步数读取。
3. 启动后在模拟页按轮查看短帖和论坛，沿「查看关联原帖」打开直接父帖。在逐轮传播图核对该运行冻结的材料图谱、模拟传播线和本轮新增传播。历史运行可在回放入口重新打开。
4. 运行完成后进入「研判报告」并选择该运行。报告的材料引用打开原始物理页，事件引用打开对应发言。报告可导出 PDF，在离线文件中核对引用。页面还展示技能及 MCP 调用记录。「深度互动」支持追问报告、询问单个角色或比较多个角色对同一问题的回答。

## 专项验证命令

所有命令从仓库根目录运行。安装 Node 22、uv、Python 3.12、OpenSpec 1.14.3、Make，以及本机生成 PDF 所需的 Pango 和中文字体。构建与质量门禁可用 `make check`，依赖及密钥审计可用 `make check-security`。在依赖就绪的工作树可单独运行用例。[本机依赖](../ops/README.md#本地开发与模型配置) · [本地门禁](../Makefile)

```sh
uv run --frozen --python 3.12 pytest -q tests/test_graph.py tests/test_demo.py
node --experimental-strip-types --test frontend/tests/graph_layout.test.mjs
openspec validate --all --strict --no-interactive
```

浏览器复测需要 Chrome 和正在提供工作台的独立本地服务。`make up` 可启动完整服务，也可在 `make check` 后用下列命令启动临时库的 API。开发机运行所需模型配置见运维说明，回放预置案例直接读取已有材料。

```sh
review_dir=$(mktemp -d)
ECHOSIM_DB_PATH="$review_dir/review.sqlite3" PYTHONPATH=backend uv run --frozen --python 3.12 uvicorn echosim.app:app --host 127.0.0.1 --port 8097 --no-access-log
```

在另一个终端执行桌面与手机复测。脚本创建独立浏览器上下文，检查失败时返回非零。CI 在 `make check` 后执行同一组场景，安全门禁由独立作业运行。[浏览器场景](../reports/browser_review/run.py) · [CI 实际顺序](../.github/workflows/checks.yml)

```sh
for width in 1440 390; do
  for scenario in feed graph workspace; do
    uv run --python 3.12 --script reports/browser_review/run.py "$scenario" --base http://127.0.0.1:8097 --channel chrome --width "$width"
  done
done
uv run --python 3.12 --script reports/browser_review/run.py feed-failure --base http://127.0.0.1:8097 --channel chrome
```

固定短网址的浏览器复测使用两个独立站点，覆盖第三方 Cookie 被禁用时的登录、旧书签、标签历史、分享和 PDF。公网复测命令可在桌面及手机尺寸核对同一短网址。[双站点与公网复测命令](../reports/review-22.md#复跑)

同一完整案例的两次历史用量用于确定每个体验项目一次性 800,000 token 的额度。本地独立复测覆盖并发、调用故障和耗尽后的回放。公网记录包括升级前创建的账号和一次真实模型扣额。[体验额度验收与复跑](../reports/review-23.md) · [公网发布与核验](../reports/2026-12-08-demo-quota-deployment.md)

状态压测使用可登录的复核员和该账号获授权的项目、运行。以相同参数比对 P95、吞吐与错误率，登记受测提交、入口和负载环境。[压测方法、命令与历史结果](../reports/bench.md)

## 里程碑和独立交接

本轮增强案例从原武大 PDF 的 25 页、53 个片段构图，核对至少 100 个去重实体。完整运行对照 50 个角色和 320 个决策，从较早轮与末轮复查传播边、物理页和事件 E320。快速运行对照 8 个决策，原四轮历史对照 16 个决策。恢复核验按所选快照的轮数和每平台决策数计算。[增强运行说明](../README.md#图谱与双平台运行)

以下顺序表示依赖。验收时按变更名在活动目录或归档记录找到对应场景，正式验收证据由验收智能体保存到 `reports/`。表格描述约定的目标，当前结果以指定提交的复测记录为准。

| 里程碑 | OpenSpec change | 可观察的完成结果 |
|---|---|---|
| M1 工程约定 | `establish-project-rules` | 从根规则能找到五类规范、七类带判据的核查和这份导航。 |
| M1 运行骨架 | `bootstrap-runnable-app` | 干净检出后一条命令启动，健康检查、结构化日志与持久化可复测；在真实 GitHub 检查 CI 与主干保护。 |
| M2 项目授权 | `add-project-access` | 以分析员、只读复核员和其他项目账号分别验证 401、403、404。 |
| M2 材料 | `ingest-and-search-evidence` | 上传和内置入口解析同一 PDF。查询处分时间线，前三条含第 7 页，点击可查看原文。 |
| M3 图谱 | `build-evidence-graph` | 由 LLM 提取节点和边，点击能查看原文；依赖故障有明确状态并可重试。 |
| M3 角色 | `prepare-simulation-cast` | 校方、学生、校友、家长、媒体、公众六类角色与假设、原题、轮数形成可重开的快照。 |
| M4 任务 | `enqueue-simulation-run` | 接口返回 202；同键并发启动 20 次只有一组 run/job，事务中断后两者同时回滚。 |
| M4 推演 | `simulate-platform-interactions` | 两个平台各完成两轮。短帖转发、论坛回复可追溯到先前的原帖。 |
| M4 恢复与回放 | `resume-and-replay-runs` | 原版快照记录双平台各四轮、每平台每轮两个决策，共 16 次。历史页可重放动作与记忆，升级后的断点仍按原快照继续。 |
| M5 报告 | `generate-grounded-report` | 版本化技能通过真实 MCP 检索材料和运行事件，分节报告的结论可点开核验。 |
| M5 深度互动 | `add-grounded-dialogue` | 报告追问、单角色及多角色同题问答各自有依据；技能停用、越权和超时可复验。 |
| M6 公网候选版 | `verify-cloud-release` | 在公网以原题新跑、重开历史、恢复备份，留存压测和远端 CI 结果、已知问题，交用户终验。 |
| 增强图谱与推演 | `expand-evidence-graph-and-simulation` | 从材料关系回到原文，在 50 人完整运行中逐轮核对传播边、父帖与原始事件编号。 |
| 研判报告 PDF | `export-grounded-report-pdf` | 从报告详情下载当前成功版本，在离线 PDF 内核对材料页码和模拟发言。 |
| 浏览器体验项目 | `add-demo-login` | 同一访客的两种角色进入同一案例，访客间隔离，复核员可下载报告，分析员可选择快速或完整推演。 |
| 图谱可读性 | `improve-graph-readability` | 桌面及手机从主要实体进入完整图谱，查阅枢纽全部邻接关系及材料出处。[图谱概览独立验收](../reports/review-17.md) |
| 事件流原帖 | `fix-event-feed-parent-post` | 从短帖和论坛的卡片在当前视口核对直接父帖、继续上溯并回到原按钮。[原帖独立验收](../reports/review-16.md) |
| 工作台浏览 | `improve-workspace-navigation` | 主内容单独滚动，项目、角色、对话、模拟轮次与报告章节可直接定位。[工作台独立验收](../reports/review-18.md) |
| 公网项目名入口 | `add-github-pages-entry` | 从项目名地址进入原服务，已有会话及受权深链可用，体验身份进入自己的案例。[公网入口独立验收](../reports/review-19.md) |
| 固定工作台短网址 | `keep-pages-workspace-url` | 首页、项目、运行和报告的主标签都显示同一短网址。复核原站授权窗、旧链接、分享与浏览历史、材料原页及完整报告。[双站点验收](../reports/review-22.md) · [分阶段上线与回滚](../reports/2026-12-08-pages-workspace-deployment.md) |
| 图谱选中摘要 | `add-graph-selection-summaries` | GRF-010～012 核对实体总结、单条有向边的关系事实、摘要来源与冻结版本。[图谱实体总结与关系摘要独立验收](../reports/review-20.md) |
| 仓库验证导航 | `document-repository-verification` | GOV-004、005 核对七类职责的实际文件、历史入口与可复跑命令。[仓库首页与验证入口独立验收](../reports/review-21.md) |

## 证据与外部资源

2026 年 12 月 8 日的图谱摘要发布记录列出公网选边与材料页、真实模型小样、远端 CI，以及两份历史运行在备份恢复前后的回读结果。[图谱摘要与仓库导航公网发布](../reports/2026-12-08-graph-summary-deployment.md)

图谱、原帖、工作台和公网入口的候选提交、远端 CI 与恢复核验由此次发布记录汇总。[本轮工作台发布](../reports/2026-12-07-workspace-release.md) · [打开 EchoSim](https://sutu1023.github.io/echosim-mf/)

2026 年 12 月 7 日增强版的公网新运行、回滚版本、恢复摘要和远端 CI 见[本次发布记录](../reports/2026-12-07-public-release.md)。本地独立验收分项记录了[体验登录](../reports/review-13.md)、[图谱与推演](../reports/review-14.md)和[报告 PDF](../reports/review-15.md)。

- 每项记录规约提交号、实现提交号、验证命令、实际结果、缺陷与复测结论。发起 `openspec validate <change名> --strict` 检查结构，按该变更的 tasks 和场景执行验收。归档后用 `openspec validate --all --strict` 复查主规约。
- 保留至少三次独立审核，其中至少两次由脚本或 AI 自审发现。并发、事务、权限分别留可复跑记录。一次真实门禁失败的提交与修复后的 CI 结果需可对应。所有测量值和成功状态以运行输出为准。
- 真实模型、远端保护或公网验证遇到所需账号、权限、网络资源缺失，协调者暂停整个流程，向用户列出最小所需信息和安全配置方式。取得资源后从停点继续；本地或固定响应的证据按其实际运行环境登记。
- 验收智能体记录“通过、失败、待外部验证”及实际问题，用户独立完成终验。成绩提交用的学期项目报告与录屏由用户在候选版本交接后进行。[项目评分说明](https://devops.hello1023.com/课件/第11课-课件-展示与复盘/index.html)
