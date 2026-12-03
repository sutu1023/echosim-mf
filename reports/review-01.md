# 01 工程治理独立验收

负责角色为 EchoSim Acceptance。受测变更为 `establish-project-rules`。验收使用独立 detached Git 工作树、OpenSpec 1.14.3 和 Python 3。初验提交为 `2805d2ff15421e33095ac5947a49af9fca47593b`，修复提交为 `8f08e3a309f5ca8de70e3c07892badc7b5cefbc6`。

| 场景 | 检查手段和通过判据 | 实际结果 |
|---|---|---|
| GOV-001 | 打开根规则指向的工程文件；逐行检查核查类别、问题和可执行判据。 | 8 份根目录和工程文档中 6 个本地 Markdown 链接均可打开。5 份工程规则独立存在，7 类核查均同时包含问题和手段。根规则保留用户提供的 CodeGraph 区块。 |
| GOV-002 | 用附件计算 SHA-256，对照原题、五步、12 个短名和各自里程碑。 | 初次脚本退出 1，发现第 05–12 行共 8 个里程碑错位。第 12 行公网候选版写作 M5，预期 M6。修复后同一断言退出 0，依次为 `1,1,2,2,3,3,4,4,4,5,5,6`。附件与导航的指纹均为 `96b600dde44afaf041ed2d9f9265843517e069b104c603080664934c2f63e877`。原题和五步文本一致，12 个短名全部匹配。 |
| GOV-003 | 对照规约和工程说明，逐项复核外部资源停点、缺陷打回、修复重测、验收后归档和用户终验。 | 三个职责从根规则可查。导航约定资源缺失交协调者，验收智能体登记结果，只有用户作终验决定。本轮实际经历了登记 GOV-002 缺陷、修复、独立复测。 |

两次提交的四类规约文件齐全，原提交和修复提交各执行一次 `openspec validate establish-project-rules --strict` 均通过。修复提交额外执行 `openspec validate --all --strict`，结果为 `1 passed, 0 failed`。严格校验验证规约结构，里程碑映射由以下内容断言单独检出。复测时的任务勾选留给规约智能体在接收本记录后更新。

## 复现同一条里程碑断言

在仓库根目录分别把下列命令的提交参数设为 `2805d2f` 和 `8f08e3a`。下面默认复测修复提交，历史对象可在归档后继续核对。

```sh
python3 - 8f08e3a <<'PY'
import re
import subprocess
import sys

doc = subprocess.check_output(
    ["git", "show", sys.argv[1] + ":docs/acceptance.md"], text=True
)
rows = re.findall(r"^\| M(\d+) [^|]*\| `([^`]+)`", doc, re.M)
expected = (1, 1, 2, 2, 3, 3, 4, 4, 4, 5, 5, 6)
assert len(rows) == len(expected)
errors = [
    f"{index:02} {name}: M{actual}, expected M{want}"
    for index, ((actual, name), want) in enumerate(zip(rows, expected), start=1)
    if int(actual) != want
]
print("\n".join(errors) or "12/12")
raise SystemExit(bool(errors))
PY
```

本记录证明治理文档场景通过。后续应用、远端 CI、公网运行及用户最终验收分别取证。
