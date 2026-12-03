# 高风险三查 · 项目权限

## 方法与判据

受测提交为 `c38a4798f6112e4aaef73e4205898a61deafdc3f`。在全新 Compose 卷创建分析员甲、只读复核员和分析员乙三个账号。甲乙分别持有不相干项目；甲通过实际页面授权复核员。三个账号使用相互隔离的浏览器会话。直接请求项目 API 后，再从甲的正常入口复核持久化的项目名称。

| 直接请求 | 判据 | 观察到的 HTTP 和 audit_events |
|---|---|---|
| 同项目复核员 PATCH 甲项目 | 应拒绝，甲的持久化项目不变 | 403，`1e3f63fc18ae4ceaa5770b9897e4b9b7`，审计结果 forbidden。 |
| 乙 GET / PATCH 甲项目 | 均与同类型不存在的 ID 返回相同 404 与错误体；乙的列表没有甲项目 | 读 `1ea2c7a951e34b01aa6bb7bc3df617d4`，写 `dc193f9e5b8d4807b9583dd64b40c65c`，均 404，审计关联甲项目 ID，写入结果 not_found。 |
| 退出后复用旧会话 GET 甲项目 | 应拒绝并记录请求 | 401，`da0a2110b4e54e539e3bba347f0cc84f`，审计结果 unauthenticated。 |

四条请求号均能从 SQLite 查到授权记录。甲的项目名在所有拒绝操作前后一致。临时验收账号和卷已清理。下列脚本用新临时库复跑同一权限矩阵和会话生命周期，具体请求号会重新生成。

```sh
uv run --frozen --python 3.12 pytest -q \
  tests/test_access.py::test_project_creation_visibility_and_permissions \
  tests/test_access.py::test_authentication_lifecycle_and_redaction
```

页面、构建坏例和整体测试结果见 [会话与授权独立验收](review-03.md)。
