# Proposal

## Why

已建立工程规则，后续功能需要统一的前后端启动、持久化和发布门禁，以便在同一真实基线上复测。

## What Changes

- 交付一条命令启动的 Vue 3 与 FastAPI 骨架、可读健康状态和带请求标识的结构化日志。
- 使用可持久化的 SQLite 存储，提供启动、检查、停止及 Compose 部署说明。
- 将质量与安全检查接入目标 GitHub 仓库，并核验 main 对应的检查要求。

## Capabilities

### New Capabilities

- `application-runtime` 定义应用从干净检出启动、报告健康和在受保护分支上运行检查的契约。

### Modified Capabilities

## Impact

新增运行入口、前端壳、后端与持久化配置、CI 和使用说明；真实远端为 sutu1023/echosim-mf。
