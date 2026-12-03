# 05 材料关系图谱独立验收

规约 `351bab6b1927b612cbd0556b5c4c33863f151ddc`，实现 `67d597ecedb93b4ec2a7502dfe61389db939ab38`。EchoSim Acceptance 使用独立 Compose 项目、隔离账号和数据库，实际导入原始 25 页武大 PDF。故障组使用隔离的本机 HTTP 模型替身，恢复组从正常业务 API 调用已配置的真实模型。浏览器以只读复核员登录。

| 场景 | 判据与实际观察 |
|---|---|
| GRF-001 | 同一项目从失败状态恢复，实际调用 deepseek-flash。运行请求 `34e678b63c664103a72a6fac7604d48a`、调用记录 `e552afd3862643368228e0017f89bc90`，数据库记有供应商响应标识、5,432 个 token 和 2,761 毫秒调用耗时。成功图谱版本 `75ff6e656dec4bffb22a256eb4f1596d` 有 8 个不同实体和 9 条有向关系；全部关系端点都存在。 |
| GRF-002 | 对 17 个元素引用逐一核对所属文档，8 个不同片段均能在相应物理页逐字找到。Chromium 点选一个图中节点及一条清单关系，均打开第 7 页各自的片段。对应 PDF 下载件的 SHA-256 与原附件一致。关系描述的处分日期可在该页时间线核查；刷新并重开图谱仍见 8 个节点、9 条边。 |
| GRF-003 | 使用实际 HTTP 模型适配器注入无效 JSON、句法有效但不属于输入的引用、缺失的边端点，以及读超时。分别得到 502 model_invalid_json、502 invalid_source、502 invalid_graph、504 model_timeout；每次 GET 都显示 failed，content 与 version_id 为空。恢复真实模型后同一项目在 GRF-001 成功。 |
| GRF-004 | 在空项目发起构图得到 409 missing_evidence，请求号 `04a0d74aaec54e969b8226ba55aa266a`。读取仍为 empty。 |
| GRF-005 | 获授权复核员可读成功版本，尝试重建返回 403，请求号 `cd1e1a09b6b5485395b88c4846c3be0a`。乙账号直接请求甲图谱或来源片段均为 404。 |

## 复跑

在受测提交运行 `uv run --frozen --python 3.12 pytest -q tests/test_graph.py` 复现故障和引用回归，运行 `make check` 和 `make check-security` 检查质量与安全。实际复测中 11 个 pytest、6 项 OpenSpec 校验、Vue 构建及安全门禁通过。物理页码、模型返回的实体数量和耗时属于这次实际运行，后续运行按有效引用和端点复核。

配置好真实模型后，按 README 以分析员登录，导入案例并在项目流程中点击“图谱”的构建按钮。页面使用的两个接口为 `POST /api/v1/projects/{id}/graph` 和 `GET /api/v1/projects/{id}/graph`。针对返回的每个 `source.id` 可读取 `GET /api/v1/projects/{id}/evidence/chunks/{source.id}`，对照材料物理页。当前五项 GRF 场景通过。
