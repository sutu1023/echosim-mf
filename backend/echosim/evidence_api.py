from urllib.parse import quote

from fastapi import APIRouter, File, Query, Request, Response, UploadFile

from .access import audit, error, project_for
from .db import connect
from .evidence import DOC_COLUMNS, MAX_BYTES, ingest, official_case, search

router = APIRouter(prefix="/api/v1/projects/{project_id}")


@router.get("/documents")
def list_documents(request: Request, project_id: str):
    project_for(request, project_id, "document.list")
    with connect(request.app.state.db_path) as conn:
        rows = conn.execute(
            f"SELECT {DOC_COLUMNS} FROM documents WHERE project_id=? ORDER BY created_at,id",
            (project_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_document(
    request: Request, project_id: str, user_id: str, filename: str, data: bytes
):
    doc, created = ingest(request.app.state.db_path, project_id, filename, data)
    audit(
        request,
        "document.ingest",
        "created" if created else "duplicate",
        user_id=user_id,
        project_id=project_id,
    )
    return {**doc, "created": created}


@router.post("/documents/case")
def load_case(request: Request, project_id: str):
    user, _ = project_for(request, project_id, "document.ingest", write=True)
    filename, data = official_case()
    return save_document(request, project_id, user["id"], filename, data)


@router.post("/documents")
def upload(request: Request, project_id: str, file: UploadFile = File(...)):
    user, _ = project_for(request, project_id, "document.ingest", write=True)
    data = file.file.read(MAX_BYTES + 1)
    return save_document(
        request, project_id, user["id"], file.filename or "材料.pdf", data
    )


@router.get("/documents/{document_id}/pages/{page}")
def read_page(request: Request, project_id: str, document_id: str, page: int):
    project_for(request, project_id, "document.page")
    with connect(request.app.state.db_path) as conn:
        row = conn.execute(
            """SELECT p.document_id,p.page,p.text,d.filename,d.page_count FROM documents d
               JOIN document_pages p ON d.id=p.document_id WHERE d.project_id=? AND d.id=? AND p.page=?""",
            (project_id, document_id, page),
        ).fetchone()
    if not row:
        raise error(404, "page_not_found", "找不到该材料或所选物理页。")
    return dict(row)


@router.get("/documents/{document_id}/pdf")
def original_pdf(request: Request, project_id: str, document_id: str):
    project_for(request, project_id, "document.download")
    with connect(request.app.state.db_path) as conn:
        row = conn.execute(
            "SELECT filename,original FROM documents WHERE project_id=? AND id=?",
            (project_id, document_id),
        ).fetchone()
    if not row:
        raise error(404, "not_found", "找不到该项目或资源。")
    return Response(
        content=row["original"],
        media_type="application/pdf",
        headers={
            "Content-Disposition": "inline; filename*=UTF-8''"
            + quote(row["filename"], safe="")
        },
    )


@router.get("/evidence/search")
def search_evidence(
    request: Request, project_id: str, q: str = Query(min_length=1, max_length=300)
):
    project_for(request, project_id, "evidence.search")
    return search(request.app.state.db_path, project_id, q)


@router.get("/evidence/chunks/{chunk_id}")
def read_chunk(request: Request, project_id: str, chunk_id: str):
    project_for(request, project_id, "evidence.read")
    with connect(request.app.state.db_path) as conn:
        row = conn.execute(
            """SELECT c.id,c.document_id,c.page,c.text,d.filename FROM evidence_chunks c JOIN documents d
               ON d.id=c.document_id WHERE d.project_id=? AND c.id=?""",
            (project_id, chunk_id),
        ).fetchone()
    if not row:
        raise error(404, "not_found", "找不到该项目或资源。")
    return dict(row)
