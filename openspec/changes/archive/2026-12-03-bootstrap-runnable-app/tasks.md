## 1. 可启动骨架

- [x] 1.1 提供 Vue 3、FastAPI、SQLite 持久化、示例配置、Compose 和 README，验收干净检出 make up 及重启留存（BOOT-001、002）。
- [x] 1.2 实现免认证健康检查、单行 JSON 请求日志和依赖失败反馈，覆盖正常与故障注入（BOOT-003、004）。

## 2. 门禁与证据

- [x] 2.1 实现 make check、make check-security，在 sutu1023/echosim-mf 启用 CI 及 main 必需检查（BOOT-005）。
- [x] 2.2 在真实 PR 验证同一检查先红后绿，保留设置与运行链接；由独立验收员复查全部 BOOT 场景（BOOT-006）。

独立验收证据见仓库根目录 `reports/review-02.md`，证据提交 `6ab4ee7f18a875169316824d287edfb35a03743a`。
