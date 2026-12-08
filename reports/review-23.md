# 体验项目 token 限额独立验收

**本地独立验收通过。** 2026 年 12 月 8 日，验收智能体从受测提交 `a8702781dc87e5c766df335d28cbc4a9a96dd190` 独立检出，复测 ACC-013 至 ACC-017、QUE-006 至 QUE-008 及两处初验缺陷。规约提交为 `f8aee9ad6e395e432f3a62486ef4458f3b32909f`。复测使用临时 SQLite、独立 uvicorn 与 worker 进程、原站及 Pages，并由本机 Chat Completions 服务记录实际收到的请求。整场额度估算采用历史供应商用量。上线后的真实模型扣额、旧账号和远端 CI 另有实测记录。[公网发布与核验](2026-12-08-demo-quota-deployment.md)

## 一场完整案例的用量

以武大 50 个角色、40 轮、320 个决策为基准。两次真实模型历史记录中，构图、画像、决策和三节报告合计分别为 **720,252、750,987 token**，其中仅决策分别为 639,991、671,742。独立运行另有 18,502 用于互动，母本两次失败的用量未知。800,000 是按较高的核心流程用量向上取整得出的额度。现版构图从 27 笔变为 53 笔，实际耗用会随输入、模型输出和重试次数变化。[历史逐项计量](2026-12-07-public-release.json) · [当前构图验证](review-20.md)

## 判据与结果

| 场景 | 普通入口操作与实测 |
|---|---|
| ACC-013 只发放一次 | 旧版原站创建体验项目，worker 完成一项决策并登记 83 token。升级后该条审计仍在，首次余额为 800,000。新扣 37 后，同一访客的原站、Pages 和复核员都读到已用 37。此后再扣至剩余 1，重启、回退旧版读取、再启用新版均保留该余额。 |
| ACC-014 免费操作与访问权限 | 一个体验项目耗尽后，复核员仍能读取图谱、回放 320 个事件并下载 PDF，分析员复用已有画像成功。上述操作没有新增外呼。匿名读取 401、复核员写入 403、跨项目读取 404。另一个访客保持满额。正式账号创建项目、导入原件并成功发出 53 笔构图请求，项目详情没有体验额度字段。 |
| ACC-015 跨进程预留 | 在收到的 HTTP 请求体上测量完整 messages 字节数并加输出上限，本次追问应预留 28,409。余额恰好相等时，原站与 Pages 均可见该笔预留。服务端尚未收到回执时，worker 无法再次预留，累计只发出一笔。另一次由三个客户端同时发起同样的请求，收到 201、429、429，供应商只收到一笔。 |
| ACC-016 未发出、故障与恢复 | 确认 TCP 端口拒连和缺少模型配置均退回全部预留。已收包后超时、缺 usage 和负 usage 分别按 28,409 估算。坏响应含有效用量 31，按 31 结算。截断、非法 JSON、成功重试三笔依次扣 11、19、23，仅产生一个事件。业务校验未通过的回执仍扣 17。另一笔在供应商收包后，把 worker 强制终止。这笔 4,332 只估算一次，原事件保留。另一个 API 并发启动时也没有结算仍活跃的预留。 |
| ACC-017 同步拒绝与部分问卷 | 两人问卷第一份有引用的回答使项目累计用量达到 800,111，第二项保留 `demo_token_quota_exceeded`，重开返回同一份回答和引用。完全受限的问卷、访谈、追问、新构图、新画像及生成报告均返回 429 和相同错误码，供应商收包数不变。 |
| QUE-006 至 QUE-008 入队与检查点 | 余额为零时用原幂等键得到同一运行，更换其快照返回 409。新启动和恢复返回 429。余额为 1 时可以入队。下一笔未获预留即停在失败检查点，返回额度错误码，没有重复事件。另用真实 worker 完成一场 320 决策的本机推演，替身固定每笔 2,100，E1 至 E320 连续，累计 672,000，剩余 128,000。 |
| 页面与恢复估算 | Chrome 158 在原站与 Pages 通过实际弹窗授权进入同一案例，两端先后显示 800,000 和 10,000。下拉切换快速与完整分别显示 16,800、672,000。低余额仍可启动，耗尽后页面停在 1/8，显示剩余 7 个决策预计 14,700，额度为零。 |

独立 API 与 worker 脚本共收到 391 笔本机模型请求，其中 320 笔属于固定用量的整场复测。核对 SQLite 中的 `reported`、`estimated`、`unsent` 后，完整性检查为 `ok`，外键异常为零。断言和故障编排见[跨进程复测](quota_review/check.py)、[本机模型服务](quota_review/loopback.py)、[双端浏览器复测](quota_review/browser.py)及[自动回归](../tests/test_demo_quota.py)。

## 缺陷复测与门禁

首个候选 `03f3b8044a8263c9140b1d9eb4640ff2d03981dc` 在两笔逐次可存储的用量求和时发生 SQLite 整数溢出，项目详情返回 500。另一例中，API 返回 9,007,199,254,740,993，浏览器显示的数少 1。修复版在两例中分别返回精确整数 9,223,372,036,854,775,848 和 9,007,199,254,740,993，仍可打开原有回放。超出 JavaScript 安全整数范围时，页面显示「已用超过体验总额」及剩余 0。

`make check` 通过 41 项 pytest、10 项前端测试、14 项严格规约检查及前端构建。`make check-security` 的密钥、npm 和 Python 依赖扫描全部通过。七项 change 任务的实现与证据已交规约智能体勾选归档。

协调智能体另用同一份正式项目快照按 20 个并发客户端持续 60 秒复查只读状态接口。门禁结束后，旧版成功 32,223/32,223，536.89 请求/秒，P95 为 92.08 ms。修复版成功 32,041/32,041，533.81 请求/秒，P95 为 126.07 ms。两组均为零错误、零模型调用。该轮吞吐相差约 0.6%，修复版尾延迟较高，前一轮修复版 P95 为 89.69 ms。共享开发机上的测量有波动，单轮数据不足以归因。[状态读取负载脚本](bench_state.py)

## 复跑

从包含本记录的仓库根目录执行。使用项目规定的 Python 3.12、Node 22、Chrome、PDF 动态库和字体。以下命令为旧版和受测版准备相同的校验后 PDF。浏览器脚本构建两套前端，所有模型请求只发往本机随机端口。[运行依赖](../ops/README.md)

```sh
uv run --frozen --python 3.12 scripts/fetch_case.py
review_dir=$(mktemp -d)
mkdir "$review_dir/old"
git archive ea005221c5da15e5261a64dca7479bca2ca689fa | tar -x -C "$review_dir/old"
git clone --quiet --local . "$review_dir/candidate"
git -C "$review_dir/candidate" checkout --quiet --detach a8702781dc87e5c766df335d28cbc4a9a96dd190
cp fixtures/wuhan-reputation.pdf "$review_dir/old/fixtures/"
cp fixtures/wuhan-reputation.pdf "$review_dir/candidate/fixtures/"
(cd "$review_dir/candidate" && make check && make check-security)
uv run --frozen --python 3.12 python reports/quota_review/check.py \
  --old "$review_dir/old" --candidate "$review_dir/candidate"
uv run --frozen --python 3.12 --with playwright==1.58.0 python reports/quota_review/browser.py \
  --candidate "$review_dir/candidate"
```
