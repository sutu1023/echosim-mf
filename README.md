# EchoSim · 武大舆情推演

EchoSim 帮助高校舆情分析员用背景材料和假设公告，在短帖、论坛两个模拟平台观察不同角色的反应。分析员可以新建推演，获授权的复核员可以回放一轮讨论，从图谱、报告或访谈打开对应的材料原页和模拟发言。

在线工作台始终使用同一个 GitHub 短网址。选择体验身份或登录正式账号时，浏览器会打开原站授权窗口。要邀请已获授权的同事查看同一项目或运行，请选择「复制项目链接」或「复制运行链接」。[打开 EchoSim](https://sutu1023.github.io/echosim-mf/)

## 快速开始

在仓库根目录使用 Docker Engine、Docker Compose v2.24 及以上版本和 Make。首次构建需要取得并校验案例 PDF。

```sh
cp .env.example .env
make up
curl -fsS http://127.0.0.1:8097/health
```

打开[本地工作台](http://127.0.0.1:8097)。`make down` 停止服务，项目数据保存在 Compose 命名卷中。阅读预置案例可离线使用已构建的服务，重新构图和启动新推演需要服务端模型配置。[运行配置与账号](ops/README.md#本地开发与模型配置)

## 仓库结构

| 路径 | 主要内容 |
| --- | --- |
| [backend/echosim/](backend/echosim/) · [frontend/](frontend/) | FastAPI、SQLite、模拟 worker，以及 Vue 工作台 |
| [tests/](tests/) · [frontend/tests/](frontend/tests/) | 接口、存储和前端自动化回归 |
| [openspec/](openspec/) · [docs/](docs/) | 能力规约、变更及归档，工程规则与验收导航 |
| [fixtures/](fixtures/) · [scripts/](scripts/) | 武大案例清单和录制，材料准备与安全检查脚本 |
| [ops/](ops/) · [reports/](reports/) | 部署、回读工具，以及独立评审、浏览器复测与性能证据 |

## 工程职责索引

| 内容 | 维护文件 |
| --- | --- |
| 规则 | [AGENTS.md](AGENTS.md) 约定三角色交接和七类核查。分领域规则覆盖[产品](docs/rules/product.md)、[后端](docs/rules/backend.md)、[安全](docs/rules/security.md)、[测试](docs/rules/testing.md)与[运维](docs/rules/operations.md)。 |
| 测试 | [接口用例](tests/test_graph.py)、[前端布局用例](frontend/tests/graph_layout.test.mjs)、[浏览器入口](reports/browser_review/run.py)和[图谱交互场景](reports/browser_review/graph.py)可按场景编号复跑。 |
| 评审 | [验收导航](docs/acceptance.md)汇总里程碑与证据。[图谱可读性评审](reports/review-17.md)记录受测版本、实际观察与结论。 |
| 三查 | [并发](reports/risk-concurrency.md)、[事务](reports/risk-transaction.md)和[权限](reports/risk-authz.md)各有用例与观察记录。 |
| 压测 | [状态读取脚本](reports/bench_state.py)产生负载，[基准记录](reports/bench.md)保存环境、参数、吞吐、P95 和错误率。 |
| 验证命令编排 | [Makefile](Makefile)定义本地门禁，[CI 工作流](.github/workflows/checks.yml)定义远端顺序、额外浏览器场景与独立安全检查。 |
| README | [仓库首页](README.md)维护产品入口、快速开始、结构、命令速查和本索引。 |

## 验证命令

以下命令均从仓库根目录运行。本地门禁使用 Node 22、uv 管理的 Python 3.12、Make、OpenSpec 1.14.3，以及 PDF 所需的 Pango 和中文字体。首次安装依赖、获取案例及查询依赖审计服务需要联网。[本机依赖](ops/README.md#本地开发与模型配置)

| 命令 | 检查内容 |
| --- | --- |
| `make web`、`make test` | 分别安装前端依赖并构建 Vue，或准备案例并运行后端 pytest。 |
| `make check` | 构建前端，运行后端和 Node 定向回归，严格校验全部 OpenSpec。 |
| `make check-security` | 运行仓库密钥检查、npm 高危依赖审计及 Python 依赖审计。 |
| `openspec validate --all --strict --no-interactive` | 单独复核主规约和活动 change。 |

已启动本地服务并安装 Chrome 后，可复测一次手机图谱交互。CI 也会以桌面尺寸复测，并检查工作台、原帖和失败路径。[专项验证步骤](docs/acceptance.md#专项验证命令)

```sh
uv run --python 3.12 --script reports/browser_review/run.py graph --base http://127.0.0.1:8097 --channel chrome --width 390
```

运行状态压测需要可登录的复核员、该账号获授权的项目和已有运行。下列环境变量填入实际值，口令由终端提示输入。默认用 20 个客户端持续读取 60 秒。[参数与历史结果](reports/bench.md)

```sh
python3 reports/bench_state.py --base-url "$ECHOSIM_ORIGIN" --project "$PROJECT_ID" --run "$RUN_ID" --username "$REVIEWER"
```

## 账号与项目

体验身份可查看本浏览器的私有案例。正式项目由管理员创建账号、分析员在项目内授权复核员。[账号创建与授权步骤](ops/README.md#账号与项目)

## 武大材料与证据检索

工作台可载入官方 25 页材料或上传自己的 PDF。按页码、原文和文档身份核对来源。[案例准备、上传与检索](fixtures/README.md#准备与检索案例)

## 图谱与双平台运行

选中材料实体或一条有向关系可阅读摘要和依据。运行绑定生成时的图谱版本，读者可按轮回看传播与父帖，并导出有引用的研判报告。[图谱、运行与报告的验收步骤](docs/acceptance.md#从图谱到报告)

## 在线备份与隔离恢复

使用 SQLite 在线快照，把已恢复的副本与原服务分别回读，核对材料、事件与报告引用。[备份、恢复与回读命令](ops/README.md#在线备份与隔离恢复)
