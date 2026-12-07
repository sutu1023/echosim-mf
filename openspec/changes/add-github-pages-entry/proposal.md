# Proposal

## Why

当前公网交付使用数字 IP，日常记忆与分享不便。项目名对应的 GitHub Pages 地址可以作为简短的公开入口，并让现有账号和历史项目继续在原有服务中使用。

## What Changes

- 在 `https://sutu1023.github.io/echosim-mf/` 发布静态入口，自动进入 `https://123.56.205.2/`，并提供可直接打开产品的普通链接。
- 转入项目、运行的深链时保留路由片段。登录、权限检查、体验案例及模拟仍发生在现有服务。
- 在发布与验收记录中登记入口、部署版本、真实浏览器验证结果及原服务健康状态。

## Capabilities

### New Capabilities

### Modified Capabilities

- `release-verification` 增补好记入口、已有会话及两种登录路径的外网验收。

## Impact

涉及独立静态页面、GitHub Pages 发布配置与交付文档。沿用仓库的 Pages 地址和产品现有公网 IP、DNS、证书、网关与会话范围。
