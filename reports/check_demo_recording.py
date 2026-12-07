"""Compare the distributed demo with an authorized export of its real source run."""

import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path


def compare(template, source, identifiers, location):
    if isinstance(template, dict):
        if not isinstance(source, dict):
            raise ValueError(f"{location} 缺少对象")
        for key, item in template.items():
            if key not in source:
                raise ValueError(f"{location}.{key} 缺少字段")
            compare(item, source[key], identifiers, f"{location}.{key}")
        return
    if isinstance(template, list):
        if not isinstance(source, list) or len(template) != len(source):
            raise ValueError(f"{location} 数量不一致")
        for index, (item, original) in enumerate(zip(template, source)):
            compare(item, original, identifiers, f"{location}[{index}]")
        return
    if isinstance(template, str):
        for placeholder, original in identifiers.items():
            template = template.replace(placeholder, original)
    if template != source:
        raise ValueError(f"{location} 与原运行记录不符")


def verify(directory, replay, graph, report):
    manifest = json.loads((directory / "wuhan-demo-manifest.json").read_text())
    packed = (directory / "wuhan-demo-v1.json.gz").read_bytes()
    if hashlib.sha256(packed).hexdigest() != manifest["sample_sha256"]:
        raise ValueError("模板与来源清单的文件指纹不符")
    sample = json.loads(gzip.decompress(packed))
    original = (directory / "wuhan-reputation.pdf").read_bytes()
    if hashlib.sha256(original).hexdigest() != sample["document_sha256"]:
        raise ValueError("模板与原件指纹不符")
    # The version-specific graph reader returns the content directly.
    graph_content = graph.get("content", graph)
    graph_id = replay["environment"]["graph_version"]
    if graph.get("version_id", graph_id) != graph_id:
        raise ValueError("图谱版本与源运行的环境快照不符")
    identifiers = {
        "@DOCUMENT@": replay["environment"]["roles"][0]["source"]["document_id"],
        "@GRAPH@": graph_id,
        "@ENVIRONMENT@": replay["environment"]["id"],
        "@RUN@": replay["run"]["run_id"],
        "@REPORT@": report["version_id"],
        "@REQUEST@": report["content"]["request_id"],
    }
    compare(
        {
            "source_run": "@RUN@", "source_graph": "@GRAPH@", "source_report": "@REPORT@",
            "source_environment": "@ENVIRONMENT@", "model": report["model"],
            "document_sha256": sample["document_sha256"],
        },
        manifest, identifiers, "manifest",
    )
    compare(sample["run"], replay["run"], identifiers, "run")
    compare(sample["graph"]["content"], graph_content, identifiers, "graph")
    compare(sample["environment"]["content"], replay["environment"], identifiers, "environment")
    compare(sample["events"], replay["events"], identifiers, "events")
    compare(sample["report"]["content"], report["content"], identifiers, "report")
    return {
        "source_run": manifest["source_run"],
        "nodes": len(graph_content["nodes"]),
        "edges": len(graph_content["edges"]),
        "roles": len(replay["environment"]["roles"]),
        "events": len(replay["events"]),
        "report_references": sum(len(s["references"]) for s in report["content"]["sections"]),
    }


def main():
    parser = argparse.ArgumentParser(description="比对真实源运行和随版本交付的案例录制")
    for name in ("replay", "graph", "report"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).resolve().parents[1] / "fixtures")
    args = parser.parse_args()
    try:
        result = verify(args.fixtures, *(json.loads(p.read_text()) for p in (args.replay, args.graph, args.report)))
    except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError) as error:
        sys.exit(f"案例来源核对失败：{error}")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
