# EchoSim 部署与运维

本地开发继续使用根目录的 `make up`。公网部署使用同一应用镜像和 SQLite 数据卷，由 Caddy 接收 80、443 端口的流量。登录会话启用 Secure、HttpOnly 与 SameSite=Strict。

## 本地开发与模型配置

在仓库根目录执行 `make up`。Compose 默认以 `echosim-mf` 为项目名，绑定 `127.0.0.1:8097` 并启动 app 和 worker。可在 `.env` 中设置 `ECHOSIM_PORT`，独立实例还要设置 `COMPOSE_PROJECT_NAME`。两项配置在后续启动和停止时沿用。运行 `docker compose logs app` 可查看服务日志。

两项服务共享 `app-data` 卷中的 `/var/lib/echosim/echosim.sqlite3`。新构图、生成环境和推演使用服务端配置 `LLM_BASE_URL`、`LLM_MODEL_NAME`、`LLM_API_KEY`，模型须提供 Chat Completions。可选 `LLM_TIMEOUT_SECONDS` 配置请求超时。将这些值注入 app 与 worker 的私有环境。模型离线时仍可阅读已保存的图谱、材料及报告。

在开发机直接运行需要 Node 22、Make、uv、Python 3.12、OpenSpec 1.14.3。报告 PDF 依赖 Pango 和中文字体。Debian/Ubuntu 可安装 `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-cjk`，macOS 可安装 `brew install pango font-noto-sans-cjk-sc`。Make 在 macOS 自动设置 Homebrew 动态库目录，直接启动开发进程时先执行 `export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib"`。

先运行 `make web` 和 `make test` 准备前端构建、案例与后端依赖，再分别在两个终端启动 API 和 worker。两个进程须使用同一 `ECHOSIM_DB_PATH` 及模型环境。

```sh
uv run --frozen --python 3.12 uvicorn --app-dir backend echosim.app:app --host 127.0.0.1 --port 8097 --no-access-log
PYTHONPATH=backend uv run --frozen --python 3.12 python -m echosim.worker
```

## 账号与项目

每个浏览器绑定的体验项目一次性获得 800,000 token。首次部署此额度时，已有项目从满额开始，历史模型调用保留作审计。武大案例从构图、准备画像到 320 个决策和报告，两次历史记录分别为 720,252 和 750,987 token。工作区按每个决策约 2,100 token 估算新推演或从检查点恢复所需的用量。[案例计量明细](../reports/2026-12-07-public-release.md#实际模型调用)

API 与 worker 应同时升级。每次模型尝试先按实际消息的 JSON 字节数和最大输出预留，收到供应商用量后按实结算。用量无法确认时按预留数计入已用，计量来源保存在 `demo_token_attempts.basis`。中断进程留下的预留在请求超时加 30 秒后转为估算，同一调用迟到的实测用量可校正该笔记录。

预置案例的两种体验身份共用该浏览器专属项目。要创建正式账号，在管理员终端执行下列命令，并在提示时输入至少 10 个字符的口令。分析员登录后选择「新建项目」，在项目页点「授权复核员」，输入已有的复核员账号即可授予项目只读权限。独立项目可使用另一分析员账号。

```sh
docker compose exec app python -m echosim.manage create-user --username analyst --display-name 分析员 --role analyst
docker compose exec app python -m echosim.manage create-user --username reviewer --display-name 复核员 --role reviewer
```

在本机可用 `PYTHONPATH=backend uv run --frozen --python 3.12 python -m echosim.manage create-user` 搭配相同的账号参数。受保护的自动化部署可通过 `--password-stdin` 接收密钥管道输入。注销会撤销服务端会话。公网 HTTPS 环境设置 `ECHOSIM_SECURE_COOKIES=true`，本地回环 HTTP 使用默认配置。

## 在线备份与隔离恢复

运行中的 app 可通过 SQLite 在线备份接口读取包含 WAL 已提交事务的一致快照。原始 PDF、项目、账号、会话、事件与报告均在库中。为每次演练选择新的备份和恢复文件名，并将它们保存在受控目录。

```sh
docker compose exec -T app python -m echosim.backup backup --output /var/lib/echosim/snapshots/release.sqlite3
docker compose exec -T app python -m echosim.backup restore --source /var/lib/echosim/snapshots/release.sqlite3 --output /var/lib/echosim/rehearsal/restored.sqlite3
```

备份默认读取 `ECHOSIM_DB_PATH`，`--source` 可选择其他本机数据库。成功输出的 JSON 包含字节数、SHA-256、`integrity_check` 和外键异常数。恢复副本可在独立端口启动，下面的路径指向已安全复制到开发机的恢复文件。

```sh
ECHOSIM_DB_PATH=/私有目录/restored.sqlite3 PYTHONPATH=backend uv run --frozen --python 3.12 uvicorn echosim.app:app --host 127.0.0.1 --port 8098 --no-access-log
```

用同一获授权复核员分别读取在线服务和隔离服务。将 `ECHOSIM_ORIGIN`、`PROJECT_ID`、`RUN_ID` 替换为受测服务、项目与已完成运行的实际值。工具从终端提示读取口令，核对原 PDF、物理页、事件、报告、引用与对话。[回读工具](verify_readback.py)

```sh
python3 ops/verify_readback.py --base-url "$ECHOSIM_ORIGIN" --project "$PROJECT_ID" --run "$RUN_ID" --username reviewer > live.json
python3 ops/verify_readback.py --base-url http://127.0.0.1:8098 --project "$PROJECT_ID" --run "$RUN_ID" --username reviewer > restored.json
diff -u live.json restored.json
```

## 准备候选镜像

在干净的受测提交上执行以下命令。当前云服务器使用 linux/amd64。构建时会校验案例 PDF 的 SHA-256。若已取得原文件，可预先运行 `python3 scripts/fetch_case.py --source "/本机/原文件.pdf"`。

```sh
revision=$(git rev-parse HEAD)
image=echosim-mf:$(git rev-parse --short=12 HEAD)
docker buildx build --platform linux/amd64 --provenance=false --load \
  --label "org.opencontainers.image.revision=$revision" -t "$image" .
printf '%s\n' "$image" > app.image
docker image save "$image" | gzip -1 > app-amd64.tar.gz
shasum -a 256 app-amd64.tar.gz > app.sha256
```

将镜像包、`app.sha256`、`app.image`、`compose.yaml`、`ops/Caddyfile` 和 `ops/compose.public.yaml` 复制到服务器的候选发布目录，保留相对路径。先备份已有 SQLite 库。在服务器校验并导入镜像，用 `docker image inspect` 核对架构及提交标签。以下 Docker 命令需以有权管理该项目容器的运维账号执行。

```sh
sha256sum -c app.sha256
docker load -i app-amd64.tar.gz
image=$(cat app.image)
docker image inspect "$image" --format '{{.Architecture}} {{index .Config.Labels "org.opencontainers.image.revision"}}'
```

## 启动与核验

服务器须允许公网 TCP 80 和 443，且能出站访问 ACME 服务。发布目录的私有 `.env` 填写以下项目，请将示例 IP 和镜像标签替换为部署值。

```dotenv
COMPOSE_PROJECT_NAME=echosim-mf
ECHOSIM_BIND=127.0.0.1
ECHOSIM_PORT=8097
ECHOSIM_IMAGE=echosim-mf:受测提交前12位
ECHOSIM_PUBLIC_IP=203.0.113.10
ECHOSIM_MODEL_ENV=/部署目录/shared/model.env
```

API 和模拟 worker 使用同一受测镜像、SQLite 卷和模型配置。两者通过 `ECHOSIM_MODEL_ENV` 指向的私有文件读取 `LLM_BASE_URL`、`LLM_MODEL_NAME` 和 `LLM_API_KEY`。将文件保存在发布目录之外，文件权限设为 600，由有运维权限的账号管理。网关只读取公网 IP。验证展开后的配置时使用 `docker compose config --quiet`。

准备 `caddy:2.11.9-alpine` 镜像后执行以下命令。更新版本时继续使用相同的项目名，应用数据、证书和 ACME 账号分别保存在原有命名卷。Caddy 为公网 IP 申请短期证书，并在运行期间自动续订。[Let's Encrypt IP 证书说明](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability)

```sh
docker compose -p echosim-mf -f compose.yaml -f ops/compose.public.yaml up -d --no-build --pull never --wait
docker compose -p echosim-mf -f compose.yaml -f ops/compose.public.yaml ps
curl --noproxy '*' -fsS http://127.0.0.1:8097/health
```

从外网用实际 IP 验证 `http://<IP>/health` 重定向到 HTTPS，`https://<IP>/health` 返回 200。浏览器打开应用后，依次验证登录、读写权限与原 PDF 回查。按本页步骤配置正式身份，部署复测记录位于 `reports/`。[账号与项目](#账号与项目)

## GitHub Pages 工作台

仓库使用 GitHub Actions 发布 Pages。`EchoSim Pages workspace` 在主分支的前端或发布工作流变动时构建 Vue，上传 `frontend/dist-pages/`，也支持从 Actions 页面手动重新发布。页面留在项目短址，通过 `VITE_API_ORIGIN` 访问 HTTPS 业务接口。原站在独立的 `/auth/workspace` 窗口识别正式账号或该浏览器的体验案例。[打开 EchoSim](https://sutu1023.github.io/echosim-mf/) · [发布工作流](../.github/workflows/pages.yml)

首次切换分三步。沿用原数据库、证书卷和私有运行配置。

1. 部署兼容应用及授权窗口，在发布目录的 `.env` 中保持 `ECHOSIM_PAGES_REDIRECT=false`。公网 Compose 将 `ECHOSIM_PUBLIC_ORIGIN` 设为原站 HTTPS，将 `ECHOSIM_PAGES_URL` 设为完整的受信 Pages 项目根地址。确认原工作台与 `/health` 可用，再检查 `/auth/workspace`。
2. 发布 Pages 工作台。入口使用 `/echosim-mf/` 作为资源基址。用真实浏览器从 Pages 授权并重开已有项目，核对材料页和报告下载。已有运行可以用「复制运行链接」交给获授权的人。
3. 验证通过后，在同一发布目录的 `.env` 中设置 `ECHOSIM_PAGES_REDIRECT=true`，执行下列命令更新网关。旧站根和 `/index.html` 返回暂时重定向；浏览器携带原片段，到达 Pages 后工作台把目标保存在当前标签页。授权、API 与健康检查继续由原站处理。

```sh
docker compose -p echosim-mf -f compose.yaml -f ops/compose.public.yaml up -d --no-deps --no-build --pull never gateway
```

需要回退时，先将 `ECHOSIM_PAGES_REDIRECT` 恢复为 `false` 并应用同一网关命令。确认旧 IP 工作台可直接打开，再恢复上版 Pages 工件与应用镜像。
