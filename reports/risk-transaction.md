# 运行及任务写入的原子性

2026-12-03，受测实现为 `aeac5f2b0f594cd26ee90bc43a4cb66d726f52d1`。验收员在独立 SQLite 库新建一个临时故障触发器。只有验收键 `independent-queue-1eadd3d764c1-rollback` 的 jobs 插入会中断。触发器能匹配，说明同一事务中前一条 runs 写入当时已经可见。请求通过正常 HTTP 接口进入应用。

| 时点 | 同键运行 / 任务 | 全库运行 / 任务 | HTTP、审计与标识 |
| --- | --- | --- | --- |
| 首次提交前 | 0 / 0 | 4 / 4 | 两个项目共有四项先前测试数据 |
| 保留触发器并提交 | 0 / 0 | 4 / 4 | 503，`queue_unavailable`。请求 `4c990609915a4cb0b6cc82fd3c7060c7` 对应 `run.enqueue / rolled_back` |
| 移除触发器，原项目、快照和键重试 | 1 / 1 | 5 / 5 | 202。请求 `49ce99bad5f54fb9ae33432398ef8e86` 对应 `run.enqueue / created`，两表运行标识均为 `088754759eac47d687a069cfb955e02e` |

在临时测试库执行以下注入，把 `<验收键>` 替换为新的测试值。通过 `POST /api/v1/projects/{project_id}/runs` 发起第一次请求后查询两表及审计，移除触发器，再重发同一请求。仓库回归命令 `uv run --frozen --python 3.12 pytest -q tests/test_queue.py` 另在应用层的两次写入之间注入异常。

```sql
CREATE TRIGGER independent_queue_fault BEFORE INSERT ON jobs
WHEN (SELECT idempotency_key FROM runs WHERE id = NEW.run_id) = '<验收键>'
BEGIN SELECT RAISE(ABORT, 'QA between run and job'); END;
-- 首次提交后查询项目与键、任务总数及 request_id 对应审计
DROP TRIGGER independent_queue_fault;
```
