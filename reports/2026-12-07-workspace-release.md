# EchoSim 工作台与公网入口交接

公网入口由 GitHub Pages 接收访问，然后进入原有 HTTPS 应用。分享链接可以携带项目或运行片段，正式用户凭原站会话读取获授权的数据。[打开 EchoSim](https://sutu1023.github.io/echosim-mf/) · [验收导航](../docs/acceptance.md)

## 四项交付

| OpenSpec change | 规约提交 | 产品提交 | 归档提交 | 场景与独立记录 |
|---|---|---|---|---|
| `improve-graph-readability` | `45b8151` | `7af57cf` | `5fbafe6` | GRF-008/009。319 个实体、138 条枢纽关系、材料页与第 1、20、40 轮。[图谱验收](review-17.md) |
| `fix-event-feed-parent-post` | `17b70db` | `aadc691` | `9600a17` | SIM-002/008/009。双平台真实父帖全文、视口、焦点、错误与重试。[原帖验收](review-16.md) |
| `improve-workspace-navigation` | `a555124`，首屏口径 `5eaa803` | `2068842`，首屏修正 `f30fc5f` | `cd0e234` | UI-001 至 UI-004。固定导航、项目/角色/对话分页、末轮、报告末章与整份 PDF。[工作台验收](review-18.md) |
| `add-github-pages-entry` | `f309496` | `91b38b4` | `e65c8e9` | REL-006/007。真实外网的登录页、项目、运行、已有会话和独立访客。[入口验收](review-19.md) |

独立验收通过后，规约智能体勾选了四个 change 的全部 20 项任务。四份增量已同步至主规约，`openspec list --json` 的活动清单为空，`openspec validate --all --strict --no-interactive` 通过 13 项主规约。

## 免费入口与工程门禁

2026 年 12 月 7 日启用仓库的 Pages 工作流前，项目网址返回 404，原站健康检查返回 200。Pages 部署 `8347085605` 发布提交 `515255de9daf32a4d6df0537c135eed9da76ff58` 后，入口返回 200，内容与已提交的静态页逐字节一致。独立浏览器于北京时间 20:03 从该入口复核了直接访问、带片段跳转、账号登录与访客体验。[入口合并记录](https://github.com/sutu1023/echosim-mf/pull/8) · [受保护分支检查](https://github.com/sutu1023/echosim-mf/actions/runs/47815454064) · [Pages 部署](https://github.com/sutu1023/echosim-mf/actions/runs/47815869173)

工作台的首次集成提交 `2068842` 通过分页和原帖回归后，独立验收员在初始滚动位置测量两平台首条正文首字的下沿与轮次控件的下沿。1440×900 的正文读数为 1147 像素，390×844 的控件读数为 1092 像素。规约智能体细化 UI-004，开发智能体收紧完成态布局。修正版的两项读数分别为 714 和 713 像素。[首屏复测](review-18.md)

最终产品提交为 `f30fc5f46c54dcd0bf117f8363f59e23cc902cf3`。在独立检出运行 `make check`，Vue 生产构建、27 个后端测试、8 个前端定向测试和当时 15 项 OpenSpec 校验全部通过。`make check-security` 的仓库密钥检查、npm 与 Python 依赖检查通过。用 linux/amd64 候选镜像启动独立临时服务，以复核员体验身份从版本接口导出完整 5 页 PDF，核对了三节正文标题。[候选版本与浏览器 CI](https://github.com/sutu1023/echosim-mf/actions/runs/47817327195)

## 公网应用与回滚

北京时间 20:14:38 完成切换前备份，检查时没有排队或执行中的模拟。20:14:53 应用启动，20:15:04 worker 启动，两者运行 `echosim-mf:f30fc5f46c54`，网关继续使用原 HTTPS 证书卷。部署工件的 OCI manifest 为 `sha256:98165ad631d79b02758778ae865281ad9c757d292663ddd9bdb725726db8b50b`，云端导入后的镜像配置摘要为 `sha256:c601d4a205b2d1924c29210a9cd585c412026040fcbf2c13bd9717b520c1e792`。上版镜像 `echosim-mf:afc358a869cc` 与发布目录仍可供回滚。

公网健康接口返回 200，数据库状态为 `ok`。公网首页与镜像文件逐字节相同，JavaScript 和 CSS 请求均返回 200。20:16 验收员由 Pages 进入同一浏览器的专属案例，复核图谱、角色材料、报告 PDF 和 E320 的直接父帖 E319，再以正式复核员重开获授权的历史运行。本轮公网读取使用既有真实模型生成的案例，运行中和失败恢复分支使用隔离环境的受控模型验证。用户可从首页进入终验。[公网浏览器复测](review-19.md) · [主干交付合并记录](https://github.com/sutu1023/echosim-mf/pull/9)

## 备份与业务回读

| SQLite 副本 | SHA-256 | 大小 | 完整性及外键 |
|---|---|---:|---|
| 切换前 `before-f30fc5f46c54-20261207-121438.sqlite` | `dbc61c72e0f6d64e80104f14ae5e63c5b303ccc5f2ef808f07a3349de29de0c8` | 33,579,008 字节 | ok，0 个异常 |
| 切换后 `after-f30fc5f46c54-20261207-121535.sqlite` | `5fa8bc8ee96cee0bafe084984d27833904de70194923b5a4b2bdfbc1d0e56f41` | 33,579,008 字节 | ok，0 个异常 |
| 断网独立卷恢复副本 | `75fc66bccd2a6c47efd28f7c3f206544f3d385a980640a8929ba0539b148ecba` | 33,579,008 字节 | ok，0 个异常 |

使用 `ops/verify_readback.py` 和已授权复核员分别读取发布前、发布后、断网恢复副本中的两份正式案例。每份各 18 个字段完全匹配，涵盖原 PDF、物理第 7 页、快照、全量事件、报告、取证记录、对话及被引用材料与发言。16 步旧运行的全量事件摘要为 `c6eb1b4454f30e17365a21617564b06740caa27752990763b93ff1581c474d54`，320 步历史运行摘要为 `6eef1a32ca99842b3799998c749c68c8723b103b782031b35d8de3e947472a08`。两份备份保存在服务器受控目录，断网演练实例已在回读后移除。[回读命令与参数](../README.md#在线备份与隔离恢复)
