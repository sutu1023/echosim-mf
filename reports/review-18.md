# 工作台滚动、分页与报告独立验收

2026 年 12 月 7 日，验收员依据规约 `a5551246d1e218309888cff57d7382c03cd4b68c` 从产品 `20688427363e5659e6f06e29fd3711bb9c63fad4` 的独立检出构建 Vue，启动单独 API 和空 SQLite，以 Chrome 158.0.8127.108 测试。每组使用独立浏览器上下文。普通分析员测试项目列表，体验分析员准备对话历史，体验复核员从浏览器入口查看完整武大案例。

| 场景 | 独立观察 |
|---|---|
| UI-001 桌面 | 1440×900，真实滚轮使右区 `scrollTop` 从 0 到 1058 px，左栏顶部仍为 0，底部退出按钮顶部仍为 854 px。身份与退出均留在视口。绿色主导航、带边线及浅阴影的白色内容卡、选中流程阶段均清晰可见。 |
| UI-002 窄屏 | 390×844，身份、退出和菜单在 62 px 高的顶栏可用，菜单可打开、收起。两平台单列，没有整页水平溢出。复核员看不到运行启动按钮，可在本轮打开原帖并操作关闭。 |
| UI-003 项目和角色 | 新普通账号先见空状态，经正常 API 建 12 个独立项目，页面按 10＋2 显示，排序与保存的项目列表逐项相同，末项可打开。50 个真实演示角色分为 9 页，末页 2 人；第 50 位的原文和 PDF 物理第 20 页一致。末页筛选成学生后回到有效页，共 6＋3 个角色。 |
| UI-003 对话和报告 | 通过授权的隔离体验分析员接口产生 7 条对话，历史分为 5＋2 条，按已保存的原顺序逐条核对。此组未配置模型，数据库中有 7 条明确的失败回答。复核员进入报告末章「后续观察」，该章节的材料片段、PDF 页链接和事件全文与授权 API 一致。实际下载 5 页 PDF，三章标题与三章各自正文均可搜到。 |
| UI-004 双平台与历史 | 运行默认打开事件流。一次选择到第 40 轮，两平台各有 4 条，E313 至 E320 的绝对序号与完整正文逐一核对。传播图、历史回放有各自入口，可切到回放下一事件。桌面和窄屏结果相同。 |

旧版 `3f64b9f7561b78faa564b178f9fcb76a9385f2cd` 的 1440px 模拟页滚动 1100px，右侧元素 `scrollTop` 仍为零，左侧栏顶部从 0 移到 −1100px。两种宽度一次呈现 50 名角色及 320 条发言；12 个试验项目在同一页全部出现。整合提交上的图谱和原帖再次用[图谱断言](review-17.md)、[原帖断言](review-16.md)独立跑通，其中包括未载入目标、故障重试及晚到响应。

## 复跑

先在待测代码准备原始案例 PDF，执行 `make web` 并启动带有独立临时数据库的 API。以下 `--local-db` 指向这一实例的同一 SQLite 文件。保留 `--screenshot-dir` 可取得两种尺寸的初始视图与事件流截图。

```sh
uv run --script reports/browser_review/run.py workspace --base http://127.0.0.1:18718 --channel chrome --screenshot-dir runtime/browser-review
uv run --script reports/browser_review/run.py workspace --base http://127.0.0.1:18718 --channel chrome --width 390 --screenshot-dir runtime/browser-review
uv run --script reports/browser_review/run.py projects --base http://127.0.0.1:18718 --channel chrome --local-db /绝对路径/独立临时库.sqlite
uv run --script reports/browser_review/run.py history --base http://127.0.0.1:18718 --channel chrome
```

两种尺寸的 `workspace` 以及单独的 `projects`、`history` 在上述产品提交均返回 0。项目和对话造数只在回环地址运行，用户、模型状态和数据都与公网资料隔离。
