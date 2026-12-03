# 武大演示材料

案例使用 MiroFish 在线演示提供的 25 页 PDF。来源地址、文件大小和 SHA-256 固定在 [材料清单](wuhan-reputation.json)。原始材料用于提供背景，撤销公告作为假设事件输入。[官方演示](https://666ghj.github.io/mirofish-demo/)

在仓库根目录运行以下命令，从官方来源取得材料并校验指纹。已有原始 PDF 时，第二种写法可离线准备同一份缓存。

```sh
python3 scripts/fetch_case.py
python3 scripts/fetch_case.py --source "/path/to/original.pdf"
```

缓存位于 `fixtures/wuhan-reputation.pdf`，由工作台的内置案例入口读取。指纹核对通过后才原子替换缓存。
