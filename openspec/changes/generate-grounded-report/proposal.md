# Proposal

## Why

完成推演后，分析员和复核员需要判断结论出自背景材料还是参与角色的模拟动作，并能定位证据。

## What Changes

- 启用版本化的“舆情研判”业务技能，从本次已完成运行生成分节报告与生成进度。
- ReportAgent 使用真实 MCP 客户端发现并调用材料检索和事件读取工具，工具上下文绑定当前项目/运行。
- 检查输出中的材料或事件引用，展示模型、技能和工具调用情况；报告可重开并从结论点回证据。

## Capabilities

### New Capabilities

- `grounded-report` 定义可审计的技能、MCP 取证、生成与带来源的分析报告。

### Modified Capabilities

## Impact

新增项目报告、业务技能与 MCP 服务/客户端适配；复用现有 PDF、事件读取、角色与授权服务。
