# 运行状态读取性能

## M4 开发机隔离基线

2026-12-03，受测提交 `aeac5f2b0f594cd26ee90bc43a4cb66d726f52d1`。Python 标准库客户端运行于 macOS 26.4，服务位于本机 Docker Desktop aarch64，Docker 分配 10 个 CPU、8,319,504,384 字节内存。独立 Compose 通过 19867 端口提供 FastAPI 与 SQLite 服务。

登录复核员、预热一次，然后在 20 个客户端上持续 60 秒闭环读取同一个已排队运行。每个客户端复用 HTTP 连接，并逐个核对返回的运行标识。登录和预热计量外执行。成功吞吐按实际耗时计算，P50 和 P95 是成功请求耗时的最近秩分位数。

| 受测版本与网络 | 读取请求 | 成功 | P50 | P95 | 成功吞吐 | 错误率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| M4 本机回环 HTTP | 37,992 | 37,992 | 29.56 ms | 51.47 ms | 633.11 次/秒 | 0.000% |

项目 `990fe81361fe413395dd3fafd3f07c22`，运行 `7cb557ac3adc4f25a7f5724ef0caae4b`。测量前后 `model_calls` 均为 13 条，新增 0 条。本轮只测已持久化状态。公网跨版本对比使用相同的公网目标、客户端及运行。

从仓库根目录运行以下命令。默认客户端数为 20、时长为 60 秒。程序从终端读取密码，也可通过标准输入传入并加 `--password-stdin`。请替换参数为待测服务的实际值。[基准脚本](bench_state.py)

```sh
python3 reports/bench_state.py --base-url "$ECHOSIM_ORIGIN" \
  --project "$PROJECT_ID" --run "$RUN_ID" --username "$REVIEWER"
```
