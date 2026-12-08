# Pages 固定短址与原站授权独立验收

规约 `b4778c7371aa54d4c09f1574af9ce0bc5645e3b6`，旧版本 `86444319cb0e0cee3e987dbc5dd94d83074f1c72`，公网后端 `6b3fe31a628a25c14685f20f5df8216ba4093dd6`，最终 Pages 前端 `8a36bcae92660f1e40dedcf3a4824232b81b27df`。本轮用例入口是 [pages_workspace.py](browser_review/pages_workspace.py)。上轮跳转版的证据见[历史验收](review-19.md)。

**独立验收通过。** UI-005/006、ACC-011/012、REL-006/007/008 的隔离和公网场景均已复核。桌面、手机的业务主标签在授权后、切换步骤、刷新和使用原书签后均显示完整的项目短址。[打开工作台](https://sutu1023.github.io/echosim-mf/)

## 旧版本复现

2026 年 12 月 8 日 18:49:55（上海时间），Chrome 158.0.8127.108 实际打开项目 Pages 首页，主标签随即离开短址，最终显示 `https://123.56.205.2/`。从带片段的 Pages 链接进入后，项目与运行标识出现在 IP 地址后。用新验收的 `--entry-only` 再次执行，浏览器到达 IP 的登录页，纯 Pages 根地址断言失败，进程退出码为 1。

1440×900、390×844 分别打开用户指定的项目 `97a419c362e84054bf81f1bda926b27d`、运行 `5f4972f4ea3842e78ac82cb5fcefa16e`。使用受控正式复核员登录，两次项目接口均返回 404，页面提示找不到资源。同一账号另能打开已获授权的项目 `004141f982c74767a48b2cd74fa32431` 与运行 `e82ee46820c946708e9359b735c62d08`，页面显示完整运行标识。19:10:39 又分别在两种尺寸直接打开用户给的旧 IP URL，目标标识完整，正式复核员两次均收到 404。

## 隔离浏览器与权限验证

从完整产品提交单独检出并安装锁定依赖，分别构建原站与 Pages，使用独立 uvicorn、静态服务器和新的 SQLite 库。Chrome 分别访问 `http://localhost:18735/echosim-mf/` 与 `http://127.0.0.1:18734`。在每个主标签启用第三方 Cookie 限制，以两个保留的测试域名验证同一枚对照 Cookie 第一方可读、嵌入另一站点后不可读。随后实际请求工作台、原站、授权和文件接口。

| 场景 | 实际操作与结果 |
| --- | --- |
| UI-005 主标签、历史与文件 | 从项目列表打开历史运行。该项目还有更新的 8 步运行，指定的 320 步运行在刷新、进入报告和再次刷新后仍正确。报告材料引用与实际返回的原文逐字一致。整份报告下载为 5 页，提取文本包含页面列出的全部 3 章。材料阅读器打开物理第 7 页，预览 iframe 指向 `#page=7`，原件经当前标签授权读取，下载件与 25 页的来源 PDF 指纹相同。后退回到报告，前进及刷新回到材料步骤。整个过程的主标签始终为 Pages 根地址。 |
| UI-006 分享与独立标签 | 实际读取系统剪贴板，两种链接分别恰含项目片段、项目和运行片段。来源标签保留原视图，桌面接收标签进入对应历史运行，390×844 接收标签进入项目并切换图谱。刷新第一个标签仍恢复其材料步骤。拿同一账号可读的项目配另一项目的运行，服务器返回 404，界面提示失败。 |
| ACC-011 原站身份与旧体验 | 新标签通过原站授权窗实际输入正式复核员凭证。第二个标签通过独立原站窗确认已有身份，无需重新输入密码。另在原站先建立访客自己的案例，用 Pages 的分析员体验入口恢复相同运行并看见启动新推演操作。新的独立访客获得另一运行。 |
| ACC-012 取消、过期与权限 | 分别模拟浏览器拦截弹窗、用户点击取消和关闭窗口，再从原目标重试成功。无权项目的运行、材料原件、报告 PDF 均为 404，复核员写入 403，退出后用原标签会话再读取为 401。隔离后端试验覆盖原站与 Pages 来源、错误校验、过期码、码绑定、并发兑换、会话期限和撤销。四次并发兑换有一次 200、三次 400。前端接收函数拒绝非指定来源、窗口及 state 的消息。 |

原件 SHA-256 为 `96b600dde44afaf041ed2d9f9265843517e069b104c603080664934c2f63e877`。阶段一提交 `d634c02c92028d0fcdea81ba6cbfa758f582c99c` 的授权和访问用例独立复跑 5 项通过。完整提交共 33 项 Python、10 项前端单测通过，开发的跨来源浏览器用例及验收员的独立用例均通过。[受控测试数据](browser_review/pages_fixtures.py) · [授权边界](../tests/test_workspace_auth.py) · [前端消息校验](../frontend/tests/pages_entry.test.mjs)

在两份单独的构建上执行同一条失效重登测试。先在原站退出，让 Pages 当前标签的会话失效，随后在该标签粘贴相同项目的分享。早期前端 `6b3fe31` 仍显示先前材料页，登录入口断言失败，退出码 1。最终前端 `8a36bca` 重新显示登录操作，授权后恢复此次分享的项目材料步骤；再次从原站退出并刷新后，体验登录回到本访客默认运行。修正版退出码 0，独立双站点全套和 10 项前端单测也通过。[会话失效与分享回归](../frontend/tests/workspace_urls.py)

## 公网分阶段复核

时间均为 2026 年 12 月 8 日，上海时区。候选镜像、工件、远端门禁与恢复资料见[运维发布记录](2026-12-08-pages-workspace-deployment.md)。

| 阶段 | 公网浏览器观测 |
| --- | --- |
| REL-008 兼容后端 | 19:22:33 运维启用后端后，19:23–19:24 实测旧 IP 首页 200，Pages 首页仍跳到旧 IP。授权配置返回精确 Pages 项目根，独立授权窗口保留在原站，健康 200，匿名身份接口 401。 |
| REL-006/007/008 Pages 工作台 | 部署 `8376875072`、合并提交 `d8ec3521dec12e13395f48883eeac6ce418c3ec8`。19:32:21–19:32:35，Chrome 从 Pages 加载 Vue 业务模块，旧 IP 首页仍返回 200。正式复核员通过原站窗口登录及复用身份，桌面与手机独立标签均留在纯 Pages 根地址。用户指定分享的实际权限为 404。对已授权实例逐项核对项目/运行分享、刷新与前后退、报告引用原文、材料物理第 7 页和原件指纹。下载的正式报告为 **7 页**，提取文本包含全部 3 章。用 Pages 工作台发布前从原站取得的同一份访客配置选择分析员，390×844 主标签留在根地址，项目和运行标识均与原站记录相同。 |
| REL-006/007/008 旧书签切换 | 19:34:16–19:34:32，实际 HTTP 302 目的地为 `https://sutu1023.github.io/echosim-mf/?entry=legacy`。浏览器携带原片段，读取后主标签回到纯根地址。1440×900 和 390×844 分别从用户指定的旧 IP 运行 URL 进入。授权前两项准确标识已进入该标签的导航状态；正式复核员授权后两次项目接口均为 404，页面告知无法访问。Pages 同目标分享也返回 404。该复核员另从旧 IP 的**项目书签和运行书签**实际进入获准项目和准确的 `e82ee468…` 运行，项目分享、材料原件和全部 3 章正文的 7 页正式 PDF 再次通过。健康 200，独立授权窗仍在原站，匿名身份接口 401。 |

最初保留在内存里的访客浏览器随验收进程中断而丢失。19:23:34 在 Pages 工作台发布前，从仍可用的原站普通体验入口建立一份替代验收案例，以复核员进入。原站首页模块是 `/assets/index-CSfUV8DF.js`，对应兼容后端产品。19:25:55 关闭并重启 Chrome，用同一专用本地配置从原站正确读回该运行。用于前后比较的均为这份案例。

第二阶段验证完成后又完整关闭 Chrome。19:34:16 在网关切换后重开同一浏览器配置，从 Pages 的分析员体验入口再次访问。手机上显示相同项目、相同运行以及分析员的启动按钮，两份实际剪贴板链接与 Pages 工作台发布前的原站标识逐项匹配。19:35:34 从正常退出入口撤销临时验收会话，再读取身份接口返回 401。已清理本轮专用的浏览器配置、私有访客标识和测试临时库。

## 复跑

在完整提交安装依赖并准备已核对指纹的武大材料。下面使用两个不同主机名、两个端口和独立的临时目录。macOS 的 PDF 依赖按[本机运行说明](../ops/README.md#本地开发与模型配置)配置。

```sh
export PYTHONPATH=backend
review_dir=$(mktemp -d)
export ECHOSIM_DB_PATH="$review_dir/review.sqlite3"
export ECHOSIM_PUBLIC_ORIGIN=http://127.0.0.1:8097
export ECHOSIM_PAGES_URL=http://localhost:4173/echosim-mf/
npm ci --prefix frontend
npm run build --prefix frontend
VITE_API_ORIGIN="$ECHOSIM_PUBLIC_ORIGIN" npm run build:pages --prefix frontend
mkdir "$review_dir/site"
ln -s "$PWD/frontend/dist-pages" "$review_dir/site/echosim-mf"
uv run --frozen --python 3.12 uvicorn echosim.app:app --host 127.0.0.1 --port 8097 --no-access-log &
api_pid=$!
python3 -m http.server 4173 --bind 127.0.0.1 --directory "$review_dir/site" &
site_pid=$!
trap 'kill "$api_pid" "$site_pid" 2>/dev/null || true' EXIT
curl --retry 20 --retry-connrefused --retry-delay 1 -fsS "$ECHOSIM_PUBLIC_ORIGIN/health"
uv run --python 3.12 --script reports/browser_review/pages_workspace.py \
  --pages "$ECHOSIM_PAGES_URL" --service "$ECHOSIM_PUBLIC_ORIGIN" \
  --local-db "$ECHOSIM_DB_PATH" --channel chrome
```

公网入口可独立复查。第二条命令交互读取已获授权的正式复核员账号与口令。

```sh
uv run --python 3.12 --script reports/browser_review/pages_workspace.py --entry-only --channel chrome
uv run --python 3.12 --script reports/browser_review/pages_workspace.py --public-stage cutover --channel chrome
uv run --python 3.12 --script reports/browser_review/pages_workspace.py --public-reviewer --channel chrome
```

发布过程中，兼容后端与 Pages 托管两道中间检查分别使用 `--public-stage backend` 和 `--public-stage pages`。网关尚未切换时，在正式账号命令后加 `--pages-only` 即可完成 Pages 业务验收。跨版本访客需先从原站的普通体验界面记录自己的项目和运行，再在同一专用浏览器配置中执行用例里的 `verify_public_visitor`，按实际值比对前后标识。
