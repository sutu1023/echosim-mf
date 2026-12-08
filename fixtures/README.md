# 武大演示材料

案例使用 MiroFish 在线演示提供的 25 页 PDF。来源地址、文件大小和 SHA-256 固定在 [材料清单](wuhan-reputation.json)。原始材料用于提供背景，撤销公告作为假设事件输入。[官方演示](https://666ghj.github.io/mirofish-demo/)

## 准备与检索案例

在仓库根目录运行以下命令，从官方来源取得材料并校验指纹。已有原始 PDF 时，第二种写法可离线准备同一份缓存。

```sh
python3 scripts/fetch_case.py
python3 scripts/fetch_case.py --source "/path/to/original.pdf"
```

缓存位于 `fixtures/wuhan-reputation.pdf`，由工作台的内置案例入口读取。指纹核对通过后才原子替换缓存。

`make up` 构建镜像时校验官方案例，`make test` 自动准备同一份材料。在项目工作台选择「载入武大案例」或「上传 PDF」，系统按原始文件指纹在当前项目内去重，提取物理页与带标识的片段。每份上传的 PDF 应有文本层，大小最多 10 MiB、页数最多 250 页。

使用获授权的身份检索「校方作出处分的时间线」，前三条命中应含物理第 7 页。打开命中可核对页码及片段，点击文件名可查看完整 PDF。项目分析员可以上传，获授权的复核员可以检索及阅读。项目 API 下的 `/documents`、`/evidence/search` 和 `/documents/{document_id}/pages/{page}` 分别提供文档、搜索和物理页入口。[材料接口](../backend/echosim/evidence_api.py)

## 可回放的真实推演

随版本分发的 `wuhan-demo-v1.json.gz` 来自 EchoSim 在上述材料上使用 deepseek-flash 的一次完整运行。含 319 个实体、356 条关系、50 名合成角色、320 条双平台发言及三节研判。清单记录源运行、图谱、环境、报告、分段 worker 的提交，以及模板和原件的 SHA-256。[采集清单](wuhan-demo-manifest.json)

登录时服务端核对指纹、页码、材料引用与事件父链，在一个 SQLite 事务内生成访客独立的项目、文档、版本、运行及引用标识。预置取证记录来自原报告，访客回放或导出不会产生新的模型调用。快速环境保留每类的首个真实画像，完整环境保留全部 50 位。

重新采集时先通过正常入口完成推演与报告，再将运行、报告及每个阶段的实际代码提交传给 `PYTHONPATH=backend uv run python -m echosim.demo_template`。用 `--help` 查看参数。导出器以只读方式打开指定来源库，仅提取选定案例的材料指纹、图谱、画像、事件、报告及取证摘要，并在保存前验证引用完整性。
