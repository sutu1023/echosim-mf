# 公网 HTTPS 部署

本地开发继续使用根目录的 `make up`。公网部署使用同一应用镜像和 SQLite 数据卷，由 Caddy 接收 80、443 端口的流量。登录会话启用 Secure、HttpOnly 与 SameSite=Strict。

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

从外网用实际 IP 验证 `http://<IP>/health` 重定向到 HTTPS，`https://<IP>/health` 返回 200。浏览器打开应用后，依次验证登录、读写权限与原 PDF 回查。账号创建使用根 README 中的管理命令，口令从终端提示或标准输入传入。部署复测记录位于 `reports/`。

## GitHub Pages 入口

仓库的 Pages 发布来源为 GitHub Actions。`EchoSim public entry` 在主分支的静态入口页或工作流发生变动时发布 `ops/pages/`，也支持在 Actions 页面手动重新发布。浏览器打开项目网址后会进入现有 HTTPS 服务，原站负责会话、项目访问及历史运行读取。[打开 EchoSim](https://sutu1023.github.io/echosim-mf/)

服务器地址变更时，同步更新静态页的工作台链接和对应的 `frontend/tests/pages_entry.test.mjs` 回归。用真实浏览器分别打开入口首页、带项目片段的链接及带运行片段的链接，核对最终地址和实际打开的数据。
