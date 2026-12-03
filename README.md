# EchoSim · 武大舆情推演

EchoSim 面向高校舆情分析人员，围绕武大案例，在两个站内模拟平台推演假设公告，并从报告、角色访谈回查依据。

本次骨架交付包含 Vue 工作台、FastAPI 健康检查和 SQLite 持久化。五步推演业务的交付顺序见[里程碑与验收导航](docs/acceptance.md)，各轮独立复测见[验收记录](reports/)。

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
