"""Check an exported report against the JSON its authorized detail view displayed."""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from xml.etree import ElementTree

from pypdf import PdfReader


def compact(value):
    return "".join(unicodedata.normalize("NFKC", value).split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inspect(pdf, stage):
    reader = PdfReader(pdf)
    positioned = subprocess.check_output(["pdftotext", "-bbox-layout", str(pdf), "-"])
    pages = ElementTree.fromstring(positioned).findall(".//{*}page")
    text = compact(subprocess.check_output(["pdftotext", str(pdf), "-"]).decode())
    content = stage["content"]
    wanted = [content["title"], content["question"], content["model"], content["skill"]["version"],
              stage["version_id"], "假设公告"]
    refs = {}
    for section in content["sections"]:
        wanted.append(section["title"])
        if not section["supported"]:
            wanted.append(section["text"])
        for ref in section["references"]:
            if ref.get("alias"):
                refs[ref["alias"]] = ref
    require(all(compact(item) in text for item in wanted), "PDF 缺少应能检索的报告信息")
    require("file:///" not in text.lower(), "导出件包含原打印机的本机路径")
    linked = []
    for page in reader.pages:
        for annotation in page.get("/Annots", []):
            item = annotation.get_object()
            if item.get("/Subtype") == "/Link":
                dest = item.get("/Dest") or item.get("/A", {}).get("/D")
                require(isinstance(dest, str) and dest in reader.named_destinations,
                        "存在离线无法定位的链接")
                linked.append(dest)
    found = set()
    for name in set(linked):
        dest = reader.named_destinations[name]
        index = reader.get_destination_page_number(dest)
        require(index is not None and 0 <= index < len(pages), "无效的目标页码")
        y = float(reader.pages[index].mediabox.height) - float(dest.top)
        lines = pages[index].findall(".//{*}line")
        heading = compact(" ".join(
            word.text or ""
            for line in lines if -4 <= float(line.attrib["yMin"]) - y <= 17
            for word in line.findall("{*}word")
        ))
        labels = set(re.findall(r"(?<![A-Za-z0-9])([DE][0-9]+)(?![0-9])", heading))
        if refs:
            require(bool(labels), "附录目标缺少可识别的编号")
        for alias in labels:
            require(alias in refs, f"出现未引用的附录项 {alias}")
            ref = refs[alias]
            if ref["kind"] == "material":
                require(compact(ref["filename"]) in heading and f'物理第{ref["page"]}页' in heading,
                        f"{alias} 的文件或物理页有误")
            else:
                require(f'模拟发言#{ref["ordinal"]}' in heading and f'第{ref["round"]}轮' in heading,
                        f"{alias} 的发言或轮数有误")
            found.add(alias)
    require(found == set(refs), "存在未能从 PDF 内链接跳转的编号")
    return {"version": stage["version_id"], "pages": len(reader.pages), "links": len(linked),
            "destinations": len(set(linked)), "verified_aliases": len(found)}


def main():
    parser = argparse.ArgumentParser(description="核对可搜索中文和内部引用跳转位置")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("report_stage", type=Path, help="报告详情接口的 JSON")
    args = parser.parse_args()
    try:
        result = inspect(args.pdf, json.loads(args.report_stage.read_text()))
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"PDF 核验失败：{exc}")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
