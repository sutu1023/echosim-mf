# 并发重复启动

2026-12-03，验收员在提交 `aeac5f2b0f594cd26ee90bc43a4cb66d726f52d1` 测试 QUE-003。20 个 HTTP 会话分别登录同一分析员，在线程屏障后同时向隔离容器的 `POST /api/v1/projects/{project_id}/runs` 发送相同快照与幂等键。每个会话保有独立 cookie。20 次请求从屏障到最后一条返回共 120.18 ms。

| 检查 | 观察 |
| --- | --- |
| HTTP | 20 次 202，20 个不同的请求标识，返回相同的运行 `7cb557ac3adc4f25a7f5724ef0caae4b` |
| 数据库 | 按项目 `990fe81361fe413395dd3fafd3f07c22` 和键 `independent-queue-1eadd3d764c1` 查得 1 条 runs；用该主键连接 jobs，查得 1 条任务，两者均为 queued |
| 审计 | 用全部 20 个请求标识查询 audit_events，1 条 created、19 条 duplicate。样本请求为 `000be6366e94476bafe99d55285892f7`、`02b8fcd115604e29a0baac6e872fa90b` |
| 键的作用域 | 项目 B 用自己的快照和相同的键提交成功，独立运行 `b01b800009c64839a4a6f27346597a80`。B 的快照用受控模型准备，A 使用之前由真实模型生成的二轮快照 |
| 不一致的重发 | 在 A 内换成四轮快照、保留原键，HTTP 409。A 的原运行、任务数量均维持 1 |

复跑应用自带的并发场景可执行 `uv run --frozen --python 3.12 pytest -q tests/test_queue.py`。独立 HTTP 复测采用 20 个已登录客户端、同一 `Idempotency-Key`、同一 JSON 字段 `environment_id`、一次线程屏障。数据库核验如下。

```sql
SELECT r.id, r.environment_id, j.run_id, j.status
FROM runs AS r LEFT JOIN jobs AS j ON j.run_id = r.id
WHERE r.project_id = ? AND r.idempotency_key = ?;
```
