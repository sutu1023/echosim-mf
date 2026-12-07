"""Typeset a published report and its scoped evidence as a self-contained PDF."""

import re
from html import escape
from unicodedata import normalize

from .access import error
from .db import connect

STYLE = """
@page {
  size: A4; margin: 22mm 19mm 20mm;
  @bottom-left { content: 'EchoSim · 舆情研判'; font-size: 8pt; color: #5d7068 }
  @bottom-right { content: counter(page) ' / ' counter(pages); font-size: 8pt; color: #5d7068 }
}
html { font-family: 'Noto Sans CJK SC', 'PingFang SC', 'Hiragino Sans GB', sans-serif; color: #223a30; font-size: 10pt; line-height: 1.65 }
h1 { margin: 0 0 4mm; font-size: 22pt; color: #204d39 }
h2 { font-size: 15pt; margin: 7mm 0 2mm; border-bottom: .3mm solid #b5c6b9; break-after: avoid }
h3 { font-size: 11pt; margin: 4mm 0 1mm; break-after: avoid }
p, blockquote { margin: 1.5mm 0 3mm; white-space: pre-wrap; overflow-wrap: anywhere; orphans: 2; widows: 2 }
blockquote { padding-left: 4mm; border-left: .7mm solid #a9bea9 }
.meta { font-size: 8pt; color: #52675b }
a { color: #155a43; text-decoration: underline }
"""
MENTION = re.compile(
    r"(?<![a-z_])(?:[deｄｅＤＥ]\s*[0-9０-９]+|(?:模拟发言|发言|事件)\s*#\s*\d+)", re.I
)
PRINT_FOOTER = re.compile(r"\s*file:///[^\r\n]+\.html?[ \t]+\d+[ \t]*/[ \t]*\d+[ \t]*", re.I)


def material_excerpt(text):
    return "\n".join(line for line in text.split("\n") if not PRINT_FOOTER.fullmatch(line))


def linked_text(text, links):
    output, start = [], 0
    for match in MENTION.finditer(text):
        output.append(escape(text[start : match.start()]))
        raw = match.group()
        normalized = normalize("NFKC", raw).upper()
        label = (
            ("E" + normalized.split("#")[-1].strip())
            if "#" in normalized
            else "".join(normalized.split())
        )
        output.append(
            f'<a href="#{links[label]}">{escape(raw)}</a>'
            if label in links
            else escape(raw)
        )
        start = match.end()
    return "".join(output) + escape(text[start:])


def evidence_entry(conn, project, run, ref, roles):
    if ref["kind"] == "material":
        row = conn.execute(
            """SELECT d.filename,c.page,c.text FROM evidence_chunks c JOIN documents d ON d.id=c.document_id
               WHERE d.project_id=? AND d.id=? AND c.id=? AND c.page=?""",
            (project, ref["document_id"], ref["id"], ref["page"]),
        ).fetchone()
        if row:
            return f"材料 · {row['filename']} · 物理第 {row['page']} 页", material_excerpt(row["text"])
    elif ref["kind"] == "event":
        row = conn.execute(
            """SELECT e.* FROM events e JOIN runs r ON r.id=e.run_id
               WHERE r.project_id=? AND r.id=? AND e.id=? AND e.ordinal=?""",
            (project, run, ref["id"], ref["ordinal"]),
        ).fetchone()
        if row:
            platform = "论坛" if row["platform"] == "forum" else "短帖平台"
            return (
                f"模拟发言 #{row['ordinal']} · {platform} · 第 {row['round']} 轮 · "
                + roles.get(row["role_id"], row["category"]),
                row["text"],
            )
    raise error(
        409, "reference_unavailable", "报告的一条引用已无法核对，暂时无法导出。"
    )


def report_html(path, project, run, version, created_at, content, env):
    roles = {role["id"]: role["identity"] for role in env["roles"]}
    skill = content["skill"]
    e = escape
    parts = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
        f"<title>{e(content['title'])}</title><style>{STYLE}</style><body>",
        f"<h1>{e(content['title'])}</h1><p>{e(content['question'])}</p>",
        f"<blockquote><b>假设公告</b>　{e(env['announcement'])}</blockquote>",
        f'<p class="meta">模型 {e(content["model"])} · {e(skill["name"])} v{e(skill["version"])}<br>'
        f"生成时间 {e(created_at)}<br>运行 {e(run)}<br>报告版本 {e(version)}</p>",
    ]
    entries = {}
    with connect(path) as conn:
        for section in content["sections"]:
            links, chips = {}, []
            for ref in section["references"]:
                key = (ref["kind"], ref["id"])
                if key not in entries:
                    heading, quote = evidence_entry(conn, project, run, ref, roles)
                    entries[key] = (f"ref-{len(entries) + 1}", heading, quote, [])
                anchor, heading, _, aliases = entries[key]
                alias = ref.get("alias")
                if alias:
                    links[alias] = anchor
                    if alias not in aliases:
                        aliases.append(alias)
                chips.append(f'<a href="#{anchor}">{e(alias or heading)}</a>')
            parts.append(
                f"<section><h2>{e(section['title'])}</h2><p>{linked_text(section['text'], links)}</p>"
            )
            if chips:
                parts.append('<p class="meta">依据　' + "　".join(chips) + "</p>")
            parts.append("</section>")
    if entries:
        parts.append('<section class="appendix"><h2>证据附录</h2>')
        for anchor, heading, text, aliases in entries.values():
            heading = " · ".join([*aliases, heading])
            parts.append(
                f'<h3 id="{anchor}">{e(heading)}</h3><blockquote>{e(text)}</blockquote>'
            )
        parts.append("</section>")
    return "".join(parts) + "</body></html>"


def render_pdf(html):
    try:
        from weasyprint import HTML
        from weasyprint.urls import URLFetcher

        return HTML(
            string=html,
            url_fetcher=URLFetcher(allowed_protocols=(), fail_on_errors=True),
        ).write_pdf()
    except Exception as exc:
        raise error(503, "pdf_unavailable", "PDF 暂时无法生成，请稍后重试。") from exc
