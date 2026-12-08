# 项目报告 · EchoSim · 后昊男组

- **项目**　EchoSim · 高校舆情推演工作台（武汉大学案例）
- **成员与分工**　后昊男（唯一成员），负责全部开发与测试，包括材料图谱、双平台推演、研判报告，以及接口和页面回归。[后端](backend/echosim/) · [前端](frontend/) · [接口测试](tests/) · [页面测试](frontend/tests/)
- **仓库地址**　[https://github.com/sutu1023/echosim-mf](https://github.com/sutu1023/echosim-mf)
- **演示视频下载地址**　<https://disk.pku.edu.cn/link/AA09587165AF0E4AAC9BB67C335911C366><br>
  **文件名**　项目演示.mp4　　**有效期限**　2027-01-07 22:24　　**提取码**　`4uJN`
- **使用的 Harness**　Codex（模型 GPT）
- **支撑记录目录**　评审、并发／事务／权限三查及压测记录均在 [reports/](reports/)。
- **提交日期**　2026-12-09

## 1. 一句话介绍

EchoSim 帮助高校舆情分析员依据背景材料，推演一份假设公告在短帖和论坛上可能引起的反应，获授权的复核员可从研判结论查回材料原页和模拟发言。[docs/acceptance.md](docs/acceptance.md)

## 2. AI 写了什么

我使用 Codex（GPT）生成项目代码、规约与文档。配套产物包括以下七项。

- **规则文件**规定规约、开发、验收三种角色的交接方式和七类核查判据。[AGENTS.md](AGENTS.md)
- **测试用例**校验运行入队幂等、项目权限和图谱标签布局。[tests/test_queue.py](tests/test_queue.py) · [tests/test_access.py](tests/test_access.py) · [frontend/tests/graph_layout.test.mjs](frontend/tests/graph_layout.test.mjs)
- **评审记录**保存受测提交、判据、缺陷与修复结果。第三节逐条引用原件。[reports/](reports/)
- **高风险三查记录**保存并发重发、写入中断和跨项目访问的实测结果与复跑命令，见第四节。
- **压测脚本与报告**记录 20 个客户端持续读取运行状态 60 秒的 P95、吞吐与错误率。[reports/bench_state.py](reports/bench_state.py) · [reports/bench.md](reports/bench.md)
- **验证命令编排**把构建、回归、规约校验与安全扫描接入 CI。[Makefile](Makefile) · [.github/workflows/checks.yml](.github/workflows/checks.yml)
- **README**给出环境准备、启动步骤、案例入口及验证命令。[README.md](README.md)

| 类别 | 核查问题 | 检查手段 |
| --- | --- | --- |
| 接口入口 | 非法、未授权请求如何返回？ | 脚本发 HTTP 请求，断言状态码和写入结果。 |
| 业务逻辑 | 状态转换符合规约吗？ | AI 自查逐项对照场景，脚本复现正反例。 |
| 数据库 | 重发或中断会多留记录吗？ | 脚本在临时库并发提交、注入故障并查表。 |
| 公共函数 | 中文、空值和边界输入能否解析？ | 单元测试断言解析结果及引用是否合法。 |
| 错误处理 | 依赖超时后能否重试？ | 脚本注入超时，查错误码、请求号及重试后的行数。 |
| 安全 | 能否跨项目读写？有无密钥或高危依赖？ | 脚本用两个项目的账号交叉访问，另跑密钥与依赖扫描。 |
| 性能 | 并发读取状态要等多久？ | 同负载脚本测 P95、吞吐与错误率，单列模型耗时。 |

## 3. 审核记录

| # | 用什么手段查 | 查了什么 | 怎么判的 | 结果 |
| --- | --- | --- | --- | --- |
| 1 | 脚本检查 | 全新检出后运行 `make check` | Vue 生产构建须通过，命令须退出 0 | 模板点击表达式编译失败，退出 2。改为具名函数后，同一命令退出 0。[reports/review-03.md](reports/review-03.md) |
| 2 | AI 自查 | 对照构图代码和两页原文，核查摘要出处 | GRF-012 要求每项事实可回查原页 | “周五交表”在第 2 页，却只引第 1 页。逐片段提取后，两页事实各有出处。[reports/review-20.md](reports/review-20.md) |
| 3 | 脚本检查 | 两笔大额用量相加后读取项目详情 | 接口须返回精确总额 | 旧版求和溢出，返回 500。修复后同一输入得到 9,223,372,036,854,775,848。[reports/review-23.md](reports/review-23.md) |
| 4 | 人工确认（后昊男） | 我打开分享链接，发现地址栏变成数字 IP | 我要求进入项目后保留 GitHub 短网址 | 要求写入 UI-005。桌面、手机脚本复测登录、切页、刷新均保留短网址。[规约](openspec/specs/workspace-presentation/spec.md) · [reports/review-22.md](reports/review-22.md) |

## 4. 高风险三查

- **并发（脚本）**　20 个 HTTP 会话用同一幂等键同时启动推演，判据是只创建一次。20 次均返回 202 和同一运行号，库中只有 1 条运行、1 条任务。[reports/risk-concurrency.md](reports/risk-concurrency.md)
- **事务（故障注入）**　用触发器中断任务写入，返回 503，同键运行和任务均为 0 条。移除故障后原键重试，返回 202，两表各有 1 条。[reports/risk-transaction.md](reports/risk-transaction.md)
- **权限（接口脚本）**　分别用失效会话读取、只读账号修改、另一项目账号读写。三种情形按规约返回 401、403、404，拒绝写入前后项目名称一致。[reports/risk-authz.md](reports/risk-authz.md)

从仓库根目录复跑三查用例。

```sh
uv run --frozen --python 3.12 pytest -q tests/test_queue.py tests/test_access.py
```

## 5. 门禁与演示

**验证命令**　从仓库根目录运行 `make check` 和 `make check-security`。主干保护要求质量与安全检查都通过。PR #1 因响应缺少 `X-Request-ID` 触发断言，合并被阻止。补上响应头后，同一测试通过。[reports/review-02.md](reports/review-02.md) · [失败 CI](https://github.com/sutu1023/echosim-mf/actions/runs/47093995569) · [修复后 CI](https://github.com/sutu1023/echosim-mf/actions/runs/47094233599)

**演示录屏**　全长 2 分 20 秒。终端依次执行上述两条命令，13 项规约全部通过，密钥扫描无匹配，npm 和 Python 依赖审计均未发现已知漏洞。随后以体验分析员进入武大案例，查看材料图谱、研判报告和学生角色访谈的发言依据。

## 6. 复盘

**代价最大的一次返工是图谱设计。** 旧版同屏展示 319 个实体、356 条关系，连线难辨。重做两张图共用的布局和交互，含回归用例共改 5 个文件。桌面与手机首屏改为 16 和 8 个实体，标签无重叠，“武汉大学”的 138 条关系均可查。[图谱改动](https://github.com/sutu1023/echosim-mf/commit/7af57cfcdc81880e5aeac635d08a68756577444c) · [reports/review-17.md](reports/review-17.md)
