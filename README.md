# EchoSim · 武大舆情推演

EchoSim 面向高校舆情分析人员，围绕武大案例，在两个站内模拟平台推演假设公告，并从报告、角色访谈回查依据。

**[打开 EchoSim](https://sutu1023.github.io/echosim-mf/)**。这个免费入口会自动进入现有 HTTPS 服务。分享某次运行时，可把地址中以 `#/projects/` 开头的部分接在入口网址后；获授权的读者登录即可打开对应项目或运行。

分析员登录后可导入武大案例、构图、建立六类角色、运行双平台推演，并生成报告及访谈。授权复核员可重开运行、回放事件、查看报告和对话。[里程碑与验收导航](docs/acceptance.md) · [独立验收记录](reports/) · [公网 HTTPS 部署](ops/README.md)

## 快速开始

需要 Docker Engine 与支持 env_file.required 的 Docker Compose v2（2.24 或以上），以及 Make。

```sh
cp .env.example .env
make up
curl -fsS http://127.0.0.1:8097/health
```

浏览器打开 http://127.0.0.1:8097 。本地端口通过 `ECHOSIM_PORT` 配置。默认仅绑定回环地址，反向代理可为公网入口提供 HTTPS。默认 Compose 项目标识为 `echosim-mf`，独立验收可在启动和停止时使用同一组 `COMPOSE_PROJECT_NAME`、`ECHOSIM_PORT`。

```sh
make down
make up
docker compose logs app
```

数据库在 Compose 命名卷 `app-data` 的 `/var/lib/echosim/echosim.sqlite3`。正常停止保留数据。健康检查直接读取持久化数据表。

## 本地开发与验证

安装 Node 22、uv、OpenSpec 1.14.3 和 Make。在根目录运行：

```sh
make check
make check-security
uv run --frozen --python 3.12 uvicorn --app-dir backend echosim.app:app --port 8097 --no-access-log
```

`make check` 构建 Vue，运行 FastAPI/SQLite 接口测试和前端定向回归，并严格验证 OpenSpec。安全门禁检查仓库密钥特征、npm 与 Python 依赖。GitHub Actions 的 `EchoSim checks` 还会以桌面和手机尺寸运行 Chrome，复核图谱、原帖和工作台。`EchoSim security` 单独报告安全检查结果。

## 账号与项目

登录页的「以分析员体验」和「以复核员体验」都可一键打开已完成的武大案例。首次进入会在本地数据库创建该浏览器专属的项目与两种身份，退出后再选另一身份仍可查看同一份历史。两种身份都可查看 40 轮传播过程、材料及研判报告，并下载 PDF。体验分析员还可在自己的项目选择快速或完整环境启动新运行，每个体验项目可同时排队或执行一场。

预置案例由 EchoSim 使用真实模型完成，回放和导出只读本地数据。快速环境从这次运行的原画像中按六类各取一人，启动新的快速或完整推演需配置服务端模型。模板清单保留原始材料指纹、模型、来源运行标识和分阶段实现提交。[案例来源与采集记录](fixtures/README.md)

首次启动后在管理员终端按提示输入至少 10 个字符的口令。密码不会成为命令参数。为第二个独立项目重复创建一个不同的分析员账号。

```sh
docker compose exec app python -m echosim.manage create-user --username analyst --display-name 分析员 --role analyst
docker compose exec app python -m echosim.manage create-user --username reviewer --display-name 复核员 --role reviewer
```

分析员登录后选择「新建项目」并命名，从项目页选择「授权复核员」填写已有的复核员账号。该账号随后可在自己的项目列表中打开只读副本视图。登录和项目分别使用 `/api/v1/auth`、`/api/v1/projects`；接口记录请求标识，可在 audit_events 表核对访问判定。注销即撤销服务端会话。公网 HTTPS 部署在私有配置中设置 `ECHOSIM_SECURE_COOKIES=true`，本地回环 HTTP 保持默认。

开发机执行管理命令可使用 `PYTHONPATH=backend uv run --frozen python -m echosim.manage create-user` 并附上以上账号参数。受保护的自动化部署可用 `--password-stdin` 从既有密钥管道输入口令。

## 武大材料与证据检索

项目详情提供「载入武大案例」和「上传 PDF」。两者按同一份原始字节计算指纹，在当前项目内去重并抽取物理页原文。来源阅读器接受任意有效页码，点击命中可回查所在页，或在浏览器中打开完整 PDF。

`make up` 构建镜像时校验官方案例。`make test` 也自动准备同一文件。离线开发可先运行 `uv run --frozen python scripts/fetch_case.py --source "/已有文件的绝对路径.pdf"`。上传上限为每文件 10 MiB、250 页，需要有文本层。

从项目页检索「校方作出处分的时间线」，前三条应包含物理第 7 页。对应服务位于 `/api/v1/projects/{id}/documents`、`/evidence/search?q=...` 和 `/documents/{document_id}/pages/{page}`。已授权复核员可以检索和阅读；写入要求该项目分析员身份。

图谱与后续智能体使用兼容 Chat Completions 的服务端设置 `LLM_BASE_URL`、`LLM_MODEL_NAME`、`LLM_API_KEY`，可选超时 `LLM_TIMEOUT_SECONDS`。将其放入仅服务端可读的部署环境或私有 env 文件。模型不可用时可继续阅读既有材料与已发布版本。项目页「图谱构建」会真实调用模型，节点和关系均可点击回查原文。

## 图谱与双平台运行

材料图谱按入库顺序分批处理全部片段，构建页可查看进度、按类型或名称定位实体，从相邻关系打开实际来源。环境页默认选择完整配置，生成六类共 50 名合成角色。每个平台各 40 轮，每平台每轮 4 个决策，共 320 次模型决策。快速配置使用 6 名角色、各 2 轮，每轮每平台 2 次决策，共 8 次。启动前可在环境选项和运行页核对预计规模。

材料图谱先显示连接最多的实体。搜索名称或别名可定位全图中的任一实体，选中后每次浏览 8 个相邻实体。模拟页默认按轮对照短帖和论坛，选择轮次可直达该轮发言。「查看关联原帖」在当前视口打开直接父帖，关闭后可继续阅读原卡片。逐轮传播图和历史回放各有独立入口。

通过现有环境入口提交 `{"profile":"full"}` 或 `{"profile":"quick"}` 即可选择新配置。原轮数请求及已保存快照沿用其既有配置。运行页的逐轮传播图叠加在该版本的材料图上，点击传播连线可回看发言与父帖。已提交的事件、顺序与角色记忆在恢复后可继续回放。

`make up` 启动同一镜像的 app 和 worker，容器共享 SQLite 持久卷。模型环境变量须同时注入两个服务。开发模式下另开终端用 `PYTHONPATH=backend uv run --frozen python -m echosim.worker` 消费同一 `ECHOSIM_DB_PATH`。启动推演后 HTTP 返回 202，短帖转发与论坛回复可以点开各自平台的关联原帖。


## 报告与访谈

分析员与项目复核员都可在已发布的报告详情选择「导出 PDF」。文件保留当前显示的版本，点击正文引用可离线跳到材料原文或对应的模拟发言。镜像内已安装 Pango 和 Noto CJK 字体。本地 Debian/Ubuntu 安装 `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-cjk`；macOS 使用 `brew install pango font-noto-sans-cjk-sc`，开发进程启动前执行 `export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib"`。

完成推演后，在「研判报告」选择同一运行并生成。每一节提供 PDF 原页与模拟发言的回查入口。「查看技能与 MCP 调用记录」列出实际工具调用。选择「深度互动」可向报告提问，或对已参演的一个或多个角色发问。多人调查按角色保存各自的回答、依据与失败原因。

## 在线备份与隔离恢复

项目、PDF 原始字节、页码、事件、报告、对话和账号数据都保存在 SQLite 中。在运行中的 app 容器执行下列命令。每次演练请给备份和副本指定新的文件名。

```sh
docker compose exec -T app python -m echosim.backup backup --output /var/lib/echosim/snapshots/release.sqlite3
docker compose exec -T app python -m echosim.backup restore --source /var/lib/echosim/snapshots/release.sqlite3 --output /var/lib/echosim/rehearsal/restored.sqlite3
```

备份默认读取 `ECHOSIM_DB_PATH`，可用 `--source` 指定本机已有的源库。命令通过 SQLite 在线备份接口读取含 WAL 的一致快照，在临时文件完成完整性及外键校验后，以仅所有者可读写的权限发布到新路径。成功时的单行 JSON 给出文件大小、SHA-256、`integrity_check` 和 `foreign_key_violations`。源库内容包含 PDF 和已保存会话，请将备份放在受限目录。

本地演练可以让单独的 app 进程读取恢复副本，复核项目、原 PDF、历史事件和报告引用。将实际副本绝对路径填入 `ECHOSIM_DB_PATH`，使用与在线实例不同的回环端口。

```sh
ECHOSIM_DB_PATH=/私有目录/restored.sqlite3 PYTHONPATH=backend uv run --frozen python -m uvicorn echosim.app:app --host 127.0.0.1 --port 8098 --no-access-log
```

使用同一获授权账号分别读取在线服务和恢复服务。下列命令会提示输入口令，并核对原 PDF、物理第 7 页、快照规定的唯一事件、报告引用、MCP 记录及三类对话。将 `PROJECT_ID` 和 `RUN_ID` 替换为目标项目及其已完成的运行。

```sh
python3 ops/verify_readback.py --base-url "$ECHOSIM_ORIGIN" --project "$PROJECT_ID" --run "$RUN_ID" --username reviewer > live.json
python3 ops/verify_readback.py --base-url http://127.0.0.1:8098 --project "$PROJECT_ID" --run "$RUN_ID" --username reviewer > restored.json
diff -u live.json restored.json
```
