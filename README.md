# EchoSim · 武大舆情推演

EchoSim 面向高校舆情分析人员，围绕武大案例，在两个站内模拟平台推演假设公告，并从报告、角色访谈回查依据。

当前可以登录、创建项目、授权复核员，导入武大案例并从中文检索结果回到 PDF 原页。[里程碑与验收导航](docs/acceptance.md) · [独立验收记录](reports/) · [公网 HTTPS 部署](ops/README.md)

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

`make check` 构建 Vue、运行 FastAPI/SQLite 接口测试并严格验证 OpenSpec；安全门禁检查仓库密钥特征、npm 与 Python 依赖。GitHub Actions 对 PR 运行 `EchoSim checks` 与 `EchoSim security`。

## 账号与项目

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

## 运行与 worker

`make up` 启动同一镜像的 app 和 worker，容器共享 SQLite 持久卷。模型环境变量须同时注入两个服务。开发模式下另开终端用 `PYTHONPATH=backend uv run --frozen python -m echosim.worker` 消费同一 `ECHOSIM_DB_PATH`。启动推演后 HTTP 返回 202，短帖转发与论坛回复可以点开各自平台的关联原帖。
