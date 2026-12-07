# 15 研判报告 PDF 独立验收

规约 `b6dba437f80da37129fa044bbcd64e4ad12260f7`，首次导出实现 `8741c8956ed1a46174e0ed9ef278a8c147286277`，分页与附录修复 `6e6134654beb8a37f13a2a0f1f4d702253bad1b9`。2026-12-07，验收员使用独立 SQLite 库、三个普通账号、Chrome 158、WeasyPrint 70.0 和 Poppler，从报告详情下载附件。

| 场景 | 操作与实测结果 |
|---|---|
| RPT-006 | 复核员保留显示第二版的页面，分析员在另一进程生成第三版。复核员点击导出仍拿到第二版，重开详情的分析员拿到第三版，两个 PDF 的版本号、正文与各自页面一致。真实武大报告由两个角色分别点击下载，均为 `application/pdf` 附件，中文文件名含版本号，两份字节完全相同。 |
| RPT-007 | 匿名下载 401，非成员使用他人路径、在自有路径替换运行、使用其他运行的版本、随机版本和失败尝试均为 404。最近一次尝试失败后原成功版本仍可下载。停用技能后复核员仍可导出。空运行读回没有版本或正文。旧版含无法还原的 D999/E999 时，网页与 PDF 同时显示“依据不足，旧版章节的引文无法核验，请重新生成。”。读取与导出前后三个计数均相同，分别为 32 次模型记录、16 次 MCP 追踪、4 个报告产物。 |
| RPT-008 | Chrome 下载真实报告后断开应用，按 PDF 内部链接目标页和标题位置逐项检查。5 页、38 个内部链接、18 个独立目标，18 个 D/E 编号均在正确的材料文件和物理页或发言序号和轮次。含依据不足章节的另一份长报告为 6 页、52 个内部链接和 24 个目标。两份文件逐页渲染检查，中文清晰可搜索，页码、段落和引用完整。 |

## 排版退回与复测

首份真实 PDF 有 6 页，第 2 页只排了三行，附录固定从第 3 页开始。来自原件的打印页脚也把本地文件地址带入摘录。修复后重导同一已发布版本，附录接在第 2 页剩余正文之后。PDF 文字中未检出本地路径，附录标题带有正文使用的 D/E 编号。物理页锚点、原件和模拟发言仍可核对。

真实报告版本为 `570f7ca73ba54d768b33c6b1a60df51f`，对应运行 `4705b69bd8334c2ca04dcb47e613af63`。三节报告分别引用 5、10、6 项。最终 PDF 为 480,863 字节，SHA-256 为 `b534e57281ebce885d856c0a299095946c5fd961618fbf6bf7a68a6d953e6e50`。[下载本次真实研判报告](examples/wuhan-40-rounds.pdf)

## 复跑

从自己的已授权报告详情下载 PDF，保存同一页面读取的 `GET /api/v1/projects/{project}/runs/{run}/report` JSON 为 `report-stage.json`。以下命令将版本和附录目标与这份 JSON 比对，任一编号指向错误页或内容时返回非零。

```sh
openspec validate export-grounded-report-pdf --strict --no-interactive
uv run --frozen --python 3.12 pytest -q tests/test_report_pdf.py tests/test_report.py
uv run --frozen --python 3.12 python reports/check_report_pdf.py report.pdf report-stage.json
pdftoppm -r 140 -png report.pdf page
```

本机独立验收 RPT-006 至 RPT-008 通过。
