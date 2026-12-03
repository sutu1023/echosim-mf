"""Project-scoped PDF ingestion and ranked retrieval with physical-page citations."""

import hashlib
import io
import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from uuid import uuid4

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .access import error
from .db import connect

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 250
MAX_TEXT = 1_000_000
DOC_COLUMNS = "id,filename,sha256,page_count,byte_count,created_at"
WORD_RE = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    words = []
    for part in WORD_RE.findall(normalized):
        if part.isascii():
            words.append(part)
        else:
            words.extend(part)
            for size in (2, 3):
                words.extend(part[i : i + size] for i in range(len(part) - size + 1))
    return words


def split_page(text: str):
    # Split near sentence ends when possible; the full page remains available for reading.
    start = 0
    while start < len(text):
        end = min(start + 520, len(text))
        if end < len(text):
            boundary = max(
                text.rfind(mark, start + 250, end) for mark in ("。", "！", "？", "\n")
            )
            if boundary >= 0:
                end = boundary + 1
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        start = end


def read_pdf(data: bytes) -> list[str]:
    if len(data) > MAX_BYTES:
        raise error(413, "document_too_large", "PDF 超过 10 MiB。")
    if not data.startswith(b"%PDF-"):
        raise error(422, "invalid_pdf", "文件不是可解析的 PDF。")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or not 1 <= len(reader.pages) <= MAX_PAGES:
            raise error(422, "unsupported_pdf", "需提供未加密且为 1–250 页的 PDF。")
        pages = []
        text_size = 0
        for page in reader.pages:
            text = unicodedata.normalize("NFKC", page.extract_text() or "").strip()
            text_size += len(text)
            if text_size > MAX_TEXT:
                raise error(413, "document_too_large", "可提取文字超过 100 万字符。")
            pages.append(text)
    except (
        PyPdfError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RecursionError,
        IndexError,
    ) as exc:
        raise error(422, "invalid_pdf", "PDF 结构损坏，无法读取。") from exc
    if not any(text.strip() for text in pages):
        raise error(422, "empty_pdf", "未提取到文字。请提供带有文本层的 PDF。")
    return pages


def official_case():
    manifest = json.loads(
        (FIXTURES / "wuhan-reputation.json").read_text(encoding="utf-8")
    )
    try:
        data = (FIXTURES / "wuhan-reputation.pdf").read_bytes()
    except OSError as exc:
        raise error(
            503, "case_unavailable", "内置案例未就绪，请联系管理员校验材料。"
        ) from exc
    if (
        len(data) != manifest["bytes"]
        or hashlib.sha256(data).hexdigest() != manifest["sha256"]
    ):
        raise error(503, "case_unverified", "内置案例未通过文件指纹校验。")
    return manifest["filename"], data


def ingest(path: Path, project_id: str, filename: str, data: bytes):
    fingerprint = hashlib.sha256(data).hexdigest()
    lookup = f"SELECT {DOC_COLUMNS} FROM documents WHERE project_id=? AND sha256=?"
    with connect(path) as conn:
        previous = conn.execute(lookup, (project_id, fingerprint)).fetchone()
        if previous:
            return dict(previous), False
    pages = read_pdf(data)
    document_id = uuid4().hex
    safe_name = Path(filename.replace("\\", "/")).name.strip()[:180] or "材料.pdf"
    with connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute(lookup, (project_id, fingerprint)).fetchone()
        if previous:
            return dict(previous), False
        conn.execute(
            """INSERT INTO documents(id,project_id,filename,sha256,page_count,byte_count,original)
               VALUES (?,?,?,?,?,?,?)""",
            (
                document_id,
                project_id,
                safe_name,
                fingerprint,
                len(pages),
                len(data),
                data,
            ),
        )
        for page_no, text in enumerate(pages, 1):
            conn.execute(
                "INSERT INTO document_pages VALUES (?,?,?)",
                (document_id, page_no, text),
            )
            for index, body in enumerate(split_page(text), 1):
                chunk_id = f"{document_id}-p{page_no}-s{index}"
                cursor = conn.execute(
                    "INSERT INTO evidence_chunks(id,document_id,page,text) VALUES (?,?,?,?)",
                    (chunk_id, document_id, page_no, body),
                )
                conn.execute(
                    "INSERT INTO evidence_fts(rowid,tokens) VALUES (?,?)",
                    (cursor.lastrowid, " ".join(tokenize(body))),
                )
        row = conn.execute(lookup, (project_id, fingerprint)).fetchone()
    return dict(row), True


def search(path: Path, project_id: str, query: str, limit: int = 8):
    terms = list(dict.fromkeys(tokenize(query)))
    # Longer overlapping words carry more information than individual characters.
    compound = [term for term in terms if len(term) >= 2]
    terms = (compound or terms)[:80]
    if not terms:
        return []
    expression = " OR ".join('"' + term + '"' for term in terms)
    with connect(path) as conn:
        rows = conn.execute(
            """SELECT c.id, c.document_id, c.page, c.text, d.filename FROM evidence_fts
               JOIN evidence_chunks c ON c.rowid=evidence_fts.rowid
               JOIN documents d ON d.id=c.document_id
               WHERE evidence_fts MATCH ? AND d.project_id=?
               ORDER BY bm25(evidence_fts), c.id LIMIT ?""",
            (expression, project_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]
