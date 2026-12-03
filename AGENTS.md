# EchoSim 工程约定

<!-- CODEGRAPH_START -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.
<!-- CODEGRAPH_END -->

## 工程规则

每次改动按业务范围读取相关规则。产品与文案见 [产品设计](docs/rules/product.md)，接口与存储见 [后端开发](docs/rules/backend.md)，权限、模型和工具见 [安全开发](docs/rules/security.md)，自动检查与证据见 [测试](docs/rules/testing.md)，运行与发布见 [部署运维](docs/rules/operations.md)。

## 三个角色与交接

- 规约智能体负责每个 change 的 proposal、specs、design、tasks。稳定的场景编号贯穿实现、反例和验收。严格校验通过后交接规约提交号。验收口径变动时，先改规约并重新校验，再重新验证受影响的场景。
- 开发智能体按已校验的 change 实现用户入口、业务逻辑和回归用例，交付提交号、运行方式、测试命令、证据位置和未验证项。
- 验收智能体用独立账号、数据或进程从正常入口复测指定提交，核对引用和失败路径。记录判据与实际结果，将缺陷和复现步骤交还开发。规约智能体在验收明确通过后勾选任务并归档。真实模型、远端 CI、公网或用户终验各自记录实际状态。

## 七类 AI 代码核查

| 类别 | 核查问题 | 检查手段和判据 |
|---|---|---|
| 接口入口 | 参数、认证、资源归属和状态码是否匹配规约？ | 从 HTTP 入口发正常、非法、未登录和越权请求，断言响应码、错误结构及数据库副作用。 |
| 业务逻辑 | 页面、作业与报告是否遵循允许的状态转换？ | AI 逐条核对 Scenario，脚本复现关键正反例。状态和可见结果必须与编号场景相符。 |
| 数据库 | 作用域、唯一性、事务与迁移是否正确？ | 用临时库验证重复提交和故障回滚，对热点查询检查查询计划，重启后复查持久化结果。 |
| 公共函数 | 中文、空值、边界和非法输入是否处理？ | 用最小输入、空输入及边界值作单元断言，对解析、授权和引用校验的关键分支保留回归测试。 |
| 错误处理 | 外部依赖失败后用户能否判断结果并安全重试？ | 注入模型超时、工具异常或写入中断。验证错误、重试后的记录数量和日志中的请求标识。 |
| 安全 | 是否可能跨项目读写、泄露密钥或引入高危依赖？ | 运行安全门禁、密钥与依赖扫描；用两个项目的测试账号覆盖接口及项目绑定的工具。 |
| 性能 | 状态读取在并发下的延迟、吞吐及错误率如何？ | 对运行状态接口执行同一组负载，记录并发、时长、P95、吞吐和错误；另列模型耗时。 |

发布前按 [验收导航](docs/acceptance.md) 汇集命令、提交号和证据。个人信息、密钥、会话凭证及原始线上敏感日志留在受控运行环境。
