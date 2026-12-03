# Proposal

## Why

需要用同一套真实登录与逐项目权限保护后续材料、推演和报告，让分析员与只读复核员能分别完成自己的工作。

## What Changes

- 登录、退出、查看授权项目、创建和重开项目。
- 提供真实可配置的两个项目账号及只读授权方式，后端按每个请求校验归属与操作。
- 审计记录用户、项目、操作、结果和请求标识。

## Capabilities

### New Capabilities

- `project-access` 定义会话、项目分析员和只读复核员的可见操作与隔离。

### Modified Capabilities

## Impact

增加用户会话、项目和成员持久化、登录与项目工作台入口。
