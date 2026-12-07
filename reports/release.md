# EchoSim 公网终验导航

2026 年 12 月 7 日的增强版本加入了一键体验、50 角色完整推演及报告 PDF 导出。当前公网项目与验收入口见[增强版发布记录](2026-12-07-public-release.md)。以下保留四轮候选版的交接记录。

**智能体预验收通过，待你终验。** 12 个变更均有独立验收记录，最后一轮直接测试了公开候选标签对应的线上版本。[最终独立验收](review-12.md)

本次终验使用《武汉大学品牌声誉深度分析报告》原 PDF 和原题“如果武汉大学发布了对肖某某处分的撤销公告，大众舆情走向会怎么样”。验收员在一个全新项目上传 25 页原件，通过同一公网服务完成了图谱、环境、模拟、报告和深度互动。项目持有人完成课程终验并决定是否接收。[登录 EchoSim](https://123.56.205.2/) · [输入来源及五步判据](../docs/acceptance.md)

## 打开受测对象

| 对象 | 内容 |
| --- | --- |
| 新项目 | `5d57c602ea75453bb8f41800f285d14b`，已给只读复核员授权。[打开项目](https://123.56.205.2/#/projects/5d57c602ea75453bb8f41800f285d14b) |
| 真实模型与快照 | `deepseek-flash`，六类角色，快照 `5b1c8c36aa8243649932df18fa71c284`。两平台各四轮，每轮每平台两次发言决策。 |
| 全新运行与报告 | 运行 `cf0ca765f2844d189d4c3ebdc808d78a`，报告 `b568d2b74c58436c8d37aca73cf4a7a2`。三节共 49 处可回查引用。 |
| 历史运行 | `3aa1e421cd8647c3b345cc7e6c5bbd49`，报告 `10b3fd0765ad4c0485a7a8fb305a5b6d`。[打开历史项目](https://123.56.205.2/#/projects/a37574ce903643aa9c3f7bb3f3a13115) |
| 产品与证据 | 公网 app 和 worker 使用 `v0.1.0-rc.1` 指向的 [9a00a7b3869cdd1e6aa20d11ed21d39e237d2c54](https://github.com/sutu1023/echosim-mf/commit/9a00a7b3869cdd1e6aa20d11ed21d39e237d2c54)。最终 main 收录评审、演练证据和规约归档，两份完整提交号及差异在[候选发布及附件 handoff.json](https://github.com/sutu1023/echosim-mf/releases/tag/v0.1.0-rc.1)。 |

请向项目持有人私下领取分析员或复核员账号。分析员可新跑、生成报告和提问，复核员可查阅两份已授权项目、回放和历史问答。自建实例可通过管理员终端建立账号。[账号创建与授权](../README.md#账号与项目)

## 现场验收与录屏入口

1. 登录并打开上表的新项目，搜索“校方作出处分的时间线”，打开物理第 7 页及原 PDF。切到「图谱构建」选择一个节点或关系，查看它引用的片段。
2. 在「环境搭建」打开四轮快照，核对六类角色、画像依据与假设公告。在「开始模拟」重开上表运行，选一条转发或回复，点开对应的前序发言。
3. 在「研判报告」选择同一运行，分别点开一条材料引用和一条发言引用。展开技能和 MCP 调用记录，可见 `search_evidence` 查询到 8 个材料片段，`read_run_events` 返回本次运行的 16 条发言。
4. 在「深度互动」用分析员身份向所选角色现场提出新问题；再打开已保存的报告追问、单角色访谈和多人同题调查。每个回答附有可读取的依据。[全新运行的逐步独立验收](review-12.md)

验收员实际追过的一条结论位于「群体分歧」。D4 指向原材料第 22 页对申诉机制的建议，E14 打开同一运行第四轮短帖平台的学生转发。随后打开多人调查 `023dbebd7c904dec8a51c15f2ddcb4a3`，可看到学生希望先公开申诉委员会的构成、产生方式与处理时限。报告追问 `f4be67ebad3e47acbbd3f3ca52055a70` 和校友访谈 `1da7587154424c089601c8a93513f7ec` 也保留在这次运行中。

新项目实际收到 25 次成功的模型响应，均有供应商响应标识。图谱与画像各 1 次，双平台决策 16 次，报告 3 次，三类问答合计 4 次。审计累计 51,820 tokens，模型响应耗时合计 33,404 毫秒。[按业务步骤汇总的实测记录](release-verification.json)

云端在线备份为 7,524,352 字节。在独立数据卷、关闭外部网络的临时容器中恢复，备份及副本完整性校验均为 `ok`，外键异常均为 0。复核员对两个项目分别执行“公网读取、隔离副本读取、再次公网读取”，每个项目的原 PDF、原页、全量事件、报告、MCP 追踪、全部对话及被引用的页、片段、发言共九项摘要逐项相等。[恢复命令](../README.md#在线备份与隔离恢复) · [两份文件与业务数据的摘要](release-verification.json)

## 独立评审、质量门禁与复跑

| 里程碑 | 逐轮证据 |
| --- | --- |
| M1 规约、骨架、主干保护 | [01 工程规范](review-01.md) · [02 启动、健康与 CI](review-02.md) |
| M2 登录授权与可定位的 PDF | [03 会话与项目](review-03.md) · [04 原文及页码](review-04.md) |
| M3 图谱与六类角色 | [05 图谱回源](review-05.md) · [06 画像及快照](review-06.md) |
| M4 两平台运行、恢复、回放 | [07 原子入队](review-07.md) · [08 互动](review-08.md) · [09 中断恢复](review-09.md) |
| M5 可追溯报告与访谈 | [10 报告与 MCP](review-10.md) · [11 真实现场问答](review-11.md) |
| M6 公网新跑与隔离演练 | [12 独立预验收](review-12.md) · [压测](bench.md) · [备份与回读记录](release-verification.json) · [已知问题](known-issues.md) |

三次实际退回与修复分别是 Vue 构建失败、快照并发返回后显示旧选择、模型正文中列出的引用无法回查。各有原始观察及修复复测。[构建退回](review-03.md) · [快照错误顺序](review-07.md#累计回归-env-003) · [引用错误和回归](review-10.md#真实缺陷与复测)

主干对管理员也强制要求 `EchoSim checks`、`EchoSim security` 两个检查通过及分支更新。公开 Actions 记录可以从 Vue 构建错误追到修复，再到本次公网产品的质量与安全检查。[失败 CI](https://github.com/sutu1023/echosim-mf/actions/runs/47099646357) · [修复 CI](https://github.com/sutu1023/echosim-mf/actions/runs/47099853547) · [受测产品 CI](https://github.com/sutu1023/echosim-mf/actions/runs/47112775936) · [最终合并检查](https://github.com/sutu1023/echosim-mf/pull/6/checks)

并发测试使用 20 个登录会话同时启动同一运行，事务测试在 run 与 job 两次写入之间注入异常，权限测试覆盖匿名、只读及跨项目访问。三份记录含命令、HTTP 状态与可定位的请求号。[并发](risk-concurrency.md) · [事务](risk-transaction.md) · [权限](risk-authz.md)

在仓库根目录执行以下命令即可重新核对工程门禁、全部主规约及新项目的已保存证据。公网回读命令会提示输入口令。

```sh
make check
make check-security
openspec validate --all --strict --no-interactive
python3 ops/verify_readback.py --base-url https://123.56.205.2 \
  --project 5d57c602ea75453bb8f41800f285d14b \
  --run cf0ca765f2844d189d4c3ebdc808d78a --username reviewer
PRODUCT=$(git rev-parse 'v0.1.0-rc.1^{commit}')
EVIDENCE=$(gh pr view 6 --repo sutu1023/echosim-mf --json mergeCommit --jq .mergeCommit.oid)
git diff --name-only "$PRODUCT" "$EVIDENCE"
```

课程报告可从输入出处、一次真实退回、一次高风险验证和以上公网运行中选取材料。演示者可按现场验收入口重开同一个项目。[参考仓库拆解](../docs/mirofish-reference.md) · [课程报告模板](https://devops.hello1023.com/课件/第11课-课件-展示与复盘/report-template.html)
