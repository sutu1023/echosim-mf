# Proposal

## Why

推演依赖不可变快照且耗时。提交动作需要快速返回可查询的任务标识，在网络重发、多人操作与异常中保住运行和任务的一致性。

## What Changes

- 从已准备的环境快照异步提交推演，返回 HTTP 202 和 run_id，提供项目范围内的状态读取。
- 为同一次启动建立幂等约束，确保 20 次同键并发提交只生成一条运行与一条任务。
- 验证创建两条记录之间故障能整体回滚，记录状态查询的性能基线。

## Capabilities

### New Capabilities

- `simulation-queue` 定义推演的异步受理、逐项目访问、幂等去重与原子提交。

### Modified Capabilities

## Impact

在既有 SQLite 与项目服务中新增运行、持久任务及状态查询，为后续 worker 提供输入。
