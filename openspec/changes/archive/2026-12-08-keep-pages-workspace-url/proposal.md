# Proposal

## Why

现有 Pages 地址只负责跳转，读者一打开工作台便看到数字 IP，无法把好记的地址作为持续使用的入口。已有分享和书签仍包含项目及运行标识，已有原站账号和体验案例也需要继续访问。

## What Changes

- **BREAKING** 将公网 Vue 工作台发布在 `https://sutu1023.github.io/echosim-mf/`。主标签页从首页到项目、运行、报告、材料始终显示该短址，提供标签页内的刷新、后退和前进。
- 在项目、运行提供复制分享链接操作。接收者可用既有片段格式指定目标，旧 HTTPS IP 链接也进入同一 Pages 工作台。
- 由用户点击打开独立的原站授权窗口，以 PKCE S256 和短时、一次性授权码复用正式身份及既有访客案例。第三方 Cookie 禁用时仍能访问已授权的业务与文件。
- 按兼容后端、Pages 应用、旧入口切换的顺序发布，用真实权限验证历史深链和正常业务入口。

## Capabilities

### New Capabilities

### Modified Capabilities

- `workspace-presentation` 增加固定短址、标签页历史、项目和运行分享及材料阅读的行为。
- `project-access` 增加跨源工作台授权、失败恢复与权限边界。
- `release-verification` 替换原来要求最终跳到 IP 的 REL-006/007，核验 Pages 实际承载业务以及老链接兼容。

## Impact

涉及 Vue 的地址与 API 访问、授权文件读取、FastAPI 身份入口、授权码与会话持久化、Pages 构建和原站兼容入口。本地同源工作台和现有项目、运行、报告数据继续可用。
