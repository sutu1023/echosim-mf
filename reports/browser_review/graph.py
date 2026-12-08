"""Inspect the real SVG, labels, source links and frozen round overlay in Chromium."""
from collections import Counter
from itertools import combinations
import re

from playwright.sync_api import expect

from common import get_json, require, stage, verify_source


def material_positions(svg):
    return svg.locator('[aria-label^="查看实体 "]').evaluate_all(
        """nodes => Object.fromEntries(nodes.map(n => [n.getAttribute('aria-label').slice(5),
                                                       n.getAttribute('transform')]))""")


def check_summary(page, graph, project, item):
    card = graph.get_by_label("材料图谱详情")
    summary = item["summary"]
    expect(card).to_have_attribute("data-selection-id", item["id"])
    expect(card.locator(".summary-body")).to_have_text(summary["text"])
    expect(card.locator(".summary-method")).to_have_text("材料摘编")
    refs = {s["id"]: s for s in item.get("sources", [item["source"]])}
    verify_source(page, card, project, refs[summary["source_ids"][0]])
    return card


def check_parallel_edges(page, graph, svg, project, data, by_name):
    # GRF-010/011: use screen coordinates on each real SVG arc, including on touch hardware.
    graph.get_by_label("定位实体").select_option(by_name["声望悖论"]["id"])
    graph.get_by_role("button", name="关闭图谱详情").click()
    edges = {edge["id"]: edge for edge in data["edges"]}
    for key, page_number, phrase in (("e1", 1, "周期性断裂"), ("e197", 14, "双刃剑")):
        edge = edges[key]
        target = svg.locator(f'[data-edge-id="{key}"]')
        svg.evaluate("s => s.scrollIntoView({block:'start'})")
        point = target.locator(".edge-hit").evaluate("""p => {
          for (const fraction of [.5, .42, .58, .34, .67, .28, .74]) {
            const xy = p.getPointAtLength(p.getTotalLength() * fraction).matrixTransform(p.getScreenCTM());
            if (document.elementFromPoint(xy.x, xy.y)?.closest('.graph-edge') === p.parentElement)
              return {x: xy.x, y: xy.y};
          }
          return null;
        }""")
        require(point is not None, f"材料边 {key} 没有可单独点击的区段")
        if page.viewport_size["width"] == 390:
            page.touchscreen.tap(point["x"], point["y"])
        else:
            page.mouse.click(point["x"], point["y"])
        card = check_summary(page, graph, project, edge)
        expect(card.get_by_role("heading")).to_have_text("武汉大学 → " + edge["label"] + " → 声望悖论")
        expect(card.locator(".summary-body")).to_contain_text(phrase)
        expect(card.locator(".summary-sources")).to_contain_text(f"第 {page_number} 页")
        bounds, canvas = card.bounding_box(), svg.bounding_box()
        if page.viewport_size["width"] == 390:
            require(abs(bounds["y"] + bounds["height"] - page.viewport_size["height"]) < 20, "窄屏详情未在视口底部")
        else:
            require(bounds["x"] >= canvas["x"] + canvas["width"], "桌面详情未在画布右侧")
        card.press("Escape")
        expect(target).to_be_focused()
        target.press("Enter")
        check_summary(page, graph, project, edge)
        graph.get_by_role("button", name="关闭图谱详情").click()
        expect(target).to_be_focused()
    listed = graph.locator(".graph-list")
    listed.locator("summary").click()
    for key in ("e1", "e197"):
        edge = edges[key]
        trigger = listed.get_by_role("button", name="武汉大学 → 声望悖论 · " + edge["label"], exact=True)
        trigger.click()
        check_summary(page, graph, project, edge).press("Escape")
        expect(trigger).to_be_focused()
    listed.locator("summary").click()


def check_polling_selection(page, project, snapshot, hub):
    # Make the normal graph GET report a rebuild, then publish the next version.
    # Each poll has fresh JSON even while the published graph version stays the same.
    url = project + "/graph"
    published, reads = False, 0

    def stage_response(route):
        nonlocal reads
        reads += 1
        if published:
            route.fulfill(json={**snapshot, "version_id": "next-graph"})
        else:
            route.fulfill(json={**snapshot, "status": "running", "progress": {"completed": reads, "total": 27}})

    page.route(url, stage_response)
    try:
        stage(page, "图谱构建")
        panel = page.locator("section.panel").filter(has=page.get_by_role("heading", name="材料关系图谱", exact=True))
        graph = panel.locator(".network-map")
        choose = graph.get_by_label("定位实体")
        choose.select_option(hub["id"])
        card = check_summary(page, graph, project, hub)
        with page.expect_response(url) as poll:
            pass
        progress = poll.value.json()["progress"]
        expect(panel.get_by_role("status")).to_have_text(f"已抽取 {progress['completed']} / 27 批片段")
        expect(card).to_have_attribute("data-selection-id", hub["id"])
        expect(choose).to_have_value(hub["id"])
        published = True
        expect(card).to_have_count(0)
        expect(choose).to_have_value("")
    finally:
        page.unroute(url, stage_response)
    return reads


def check(page, run):
    project = run.rsplit("/runs/", 1)[0]
    snapshot = get_json(page, project + "/graph")
    data = snapshot["content"]
    by_name = {n["label"]: n for n in data["nodes"]}
    names = {n["id"]: n["label"] for n in data["nodes"]}
    require((len(by_name), len(data["edges"])) == (319, 356), "图谱验收需使用固定武大案例")
    degree = Counter(i for edge in data["edges"] for i in {edge["from"], edge["to"]})
    stage(page, "图谱构建")
    graph = page.locator(".network-map")
    svg = graph.get_by_role("group", name="材料实体及有向关系图")
    svg.locator(".graph-node").first.wait_for()
    positions = material_positions(svg)
    cap = 8 if page.viewport_size["width"] == 390 else 16
    require(0 < len(positions) <= cap, f"初始可见 {len(positions)} 个实体，视口上限 {cap}")
    shown = {by_name[name]["id"] for name in positions}
    require(min(degree[n] for n in shown) >= max(degree[n] for n in names if n not in shown),
            "概览遗漏连接数更高的实体")
    expect(graph).to_contain_text(re.compile(r"全图\s*319\s*个实体、\s*356\s*条材料关系"))
    labels = svg.locator(".graph-node text").evaluate_all(
        """els => els.map(e => {const r = e.getBoundingClientRect();
                   return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,text:e.textContent}})""")
    require(len(labels) >= 2, "概览未展示可对照的多个标签")
    for a, b in combinations(labels, 2):
        overlaps = (a["x"] < b["right"] and a["right"] > b["x"] and
                    a["y"] < b["bottom"] and a["bottom"] > b["y"])
        require(not overlaps, f"标签相交：{a['text']}、{b['text']}")

    initial_view = svg.get_attribute("viewBox")
    graph.get_by_role("button", name="放大图谱").click()
    zoomed = svg.get_attribute("viewBox")
    require(zoomed != initial_view, "放大未改变取景")
    svg.scroll_into_view_if_needed()
    box = svg.bounding_box()
    page.mouse.move(box["x"] + 10, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 45, box["y"] + box["height"] / 2 + 20, steps=3)
    page.mouse.up()
    require(svg.get_attribute("viewBox") != zoomed, "拖动未移动取景")
    graph.get_by_role("button", name="全图").click()
    expect(svg).to_have_attribute("viewBox", initial_view)

    hub = by_name["武汉大学"]
    hub_node = svg.get_by_role("button", name="查看实体 武汉大学", exact=True)
    for element in (hub_node.locator("text"), hub_node):
        element.scroll_into_view_if_needed()
        box = element.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        if page.viewport_size["width"] == 390:
            page.touchscreen.tap(x, y)
        else:
            page.mouse.click(x, y)
        check_summary(page, graph, project, hub).press("Escape")
        expect(hub_node).to_be_focused()
        graph.get_by_role("button", name="全图").click()

    search = graph.get_by_role("searchbox", name="搜索实体")
    choose = graph.get_by_label("定位实体")
    isolated = next(n for n in data["nodes"] if degree[n["id"]] == 0)
    search.fill(isolated["label"])
    choose.select_option(isolated["id"])
    check_summary(page, graph, project, isolated).press("Escape")
    expect(choose).to_be_focused()
    graph.get_by_role("button", name="全图").click()
    graph.get_by_label("实体类型").select_option(isolated["kind"])
    expected_ids = {n["id"] for n in data["nodes"] if n["kind"] == isolated["kind"]}
    options = set(choose.locator("option").evaluate_all("els => els.map(e => e.value)")) - {""}
    require(options == expected_ids, "类型筛选未覆盖完整图谱")
    graph.get_by_role("button", name="全图").click()
    search.fill("WHU")
    choose.select_option(hub["id"])
    check_summary(page, graph, project, hub)
    incident = [e for e in data["edges"] if hub["id"] in {e["from"], e["to"]}]
    neighbors = {names[i] for e in incident for i in {e["from"], e["to"]} - {hub["id"]}}
    require(len(incident) == 138, "武大枢纽验收输入不符")
    observed, batches = set(), 0
    while True:
        batch = set(material_positions(svg)) - {hub["label"]}
        require(0 < len(batch) <= 8 and not batch & observed, "邻居每批数量或连续性不符")
        observed.update(batch)
        batches += 1
        next_button = graph.get_by_role("button", name="下一批邻居")
        if next_button.is_disabled():
            break
        next_button.click()
    require(observed == neighbors, "分批浏览漏掉相邻实体")
    selection = graph.locator(".graph-selection")
    selection.get_by_text(re.compile("查看相邻关系")).click()
    buttons = selection.locator("[data-neighbor]")
    def edge_text(e):
        return names[e["from"]] + " → " + names[e["to"]] + " · " + e["label"]
    require(Counter(buttons.all_inner_texts()) == Counter(edge_text(e) for e in incident), "相邻关系清单与保存的边不符")
    edge = incident[-1]
    selection.get_by_role("button", name=edge_text(edge), exact=True).click()
    check_summary(page, graph, project, edge).press("Escape")
    expect(selection.locator(f'[data-neighbor="{edge["id"]}"]')).to_be_focused()
    graph.get_by_role("button", name="全图").click()
    check_parallel_edges(page, graph, svg, project, data, by_name)

    stage(page, "开始模拟")
    tab = page.get_by_role("button", name="逐轮传播图", exact=True)
    panel = page.locator(".propagation-panel")
    tab.or_(panel.get_by_role("heading", name="逐轮传播图")).first.wait_for()
    if tab.count():
        tab.click()
    plot = panel.get_by_role("group", name="材料实体及有向关系图")
    plot.locator(".graph-node").first.wait_for()
    panel.get_by_label("定位实体").select_option(hub["id"])
    check_summary(page, panel, project, hub)
    landmarks = material_positions(plot)
    events = get_json(page, run + "/events")
    counts = {}
    for number in (1, 20, 40, 1):
        panel.get_by_label("查看轮次").select_option(str(number))
        expected = {e["ordinal"] for e in events if e["round"] <= number and e["parent_id"]}
        links = plot.locator(".flow-link")
        expect(links).to_have_count(len(expected))
        drawn = links.evaluate_all("""els => els.map(e => [Number(e.getAttribute('aria-label').split('#')[1]),
                                                             e.getAttribute('stroke')])""")
        require({n for n, color in drawn} == expected, "显示了未来事件或漏掉已发生的传播")
        current = {e["ordinal"] for e in events if e["round"] == number and e["parent_id"]}
        if expected - current:
            require({color for n,color in drawn if n in current}.isdisjoint({color for n,color in drawn if n not in current}),
                    "当轮传播没有独立可辨色")
        require(material_positions(plot) == landmarks, "切换轮次改变了材料位置")
        counts[number] = len(expected)
    toggle = panel.get_by_role("button", name="显示模拟传播层")
    toggle.click()
    expect(plot.locator(".flow-link")).to_have_count(0)
    require(material_positions(plot) == landmarks, "关闭图层改变了材料位置")
    check_summary(page, panel, project, hub)
    toggle.click()
    expect(plot.locator(".flow-link")).to_have_count(counts[1])
    link = plot.locator(".flow-link").first
    ordinal = int(link.get_attribute("aria-label").split("#")[1])
    link.press("Enter")
    event = next(e for e in events if e["ordinal"] == ordinal)
    article = panel.locator(":scope > article")
    expect(article).to_contain_text(event["text"])
    parent = next(e for e in events if e["id"] == event["parent_id"])
    article.get_by_role("button", name=f"查看关联原帖 #{parent['ordinal']}").click()
    expect(article).to_contain_text(parent["text"])
    rebuild_reads = check_polling_selection(page, project, snapshot, hub)
    return {"overview": len(shown), "labels_without_overlap": len(labels), "hub_edges": len(incident),
            "unique_neighbors": len(observed), "batches": batches, "parallel_edges": {"e1": 1, "e197": 14},
            "label_selection": hub["id"], "rebuild_reads": rebuild_reads, "propagation_edges": counts}
