"""Prepare and verify the PDF used by the Wuhan University demonstration."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MANIFEST = FIXTURES / "wuhan-reputation.json"
CACHE = FIXTURES / "wuhan-reputation.pdf"


def verify(data: bytes, manifest: dict) -> None:
    if len(data) != manifest["bytes"] or hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise ValueError("PDF 的长度或 SHA-256 与官方案例指纹不符")


def download(manifest: dict) -> bytes:
    request = Request(manifest["source_url"], headers={"User-Agent": "EchoSim case fetcher"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                return response.read(manifest["bytes"] + 1)
        except (OSError, HTTPException):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)
    raise RuntimeError("案例下载未完成")


def prepare(source: Path | None) -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if source is None and CACHE.is_file() and CACHE.stat().st_size == manifest["bytes"]:
        try:
            verify(CACHE.read_bytes(), manifest)
            return
        except ValueError:
            pass

    if source is None:
        data = download(manifest)
    else:
        with source.open("rb") as provided:
            data = provided.read(manifest["bytes"] + 1)
    verify(data, manifest)

    with tempfile.NamedTemporaryFile(dir=FIXTURES, prefix=".wuhan-", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            pending.chmod(0o644)
            pending.replace(CACHE)
        finally:
            pending.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="use an existing original PDF instead of the official download")
    args = parser.parse_args()
    try:
        prepare(args.source)
    except (OSError, HTTPException, ValueError) as error:
        sys.exit(f"准备武大案例失败：{error}")
    print(f"武大案例已校验：{CACHE.name}")
