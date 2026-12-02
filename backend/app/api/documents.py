"""知识库文档管理路由（仅管理员）。"""
import asyncio
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import upload_limiter
from app.core.security import require_admin
from app.models.document import Document
from app.models.knowledge import DocumentVersion
from app.models.user import User
from app.observability.audit import record_audit
from app.observability.metrics import metrics
from app.observability.tracing import span
from app.schemas.document import DocumentListResponse, DocumentOut, DocumentVersionOut
from app.schemas.document_intelligence import DocumentAnalysisOut
from app.schemas.user import MessageResponse
from app.services import knowledge_service as kb_svc
from app.services.document_intelligence import (
    DocumentIntelligenceError,
    parse_bytes,
    parser_capabilities,
)
from app.services.document_service import (
    add_document_version,
    create_and_process,
    rebuild_index,
    remove_document,
    rollback_to_version,
)
from app.services.loader import SUPPORTED

# 单一来源的扩展名白名单：以运行时配置为准，并与实际解析器能力取交集。
# 之前 UI/配置宣称支持 png/jpg，但上传接口用 loader.SUPPORTED 拒绝，前后矛盾。
UPLOAD_EXTENSIONS = sorted(settings.allowed_extension_set & SUPPORTED)

router = APIRouter(prefix="/api/documents", tags=["知识库"])


@router.get("/capabilities")
def capabilities(_: Annotated[User, Depends(require_admin)]):
    """Return enabled parsers, upload limits, and explicit OCR status."""
    return parser_capabilities()


@router.get("", response_model=DocumentListResponse)
def list_documents(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    search: str = Query(default="", description="按文件名模糊搜索"),
    page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(default=10, ge=1, le=100, description="每页条数"),
):
    """返回知识库文档分页列表（仅管理员），支持按文件名搜索，按创建时间倒序。"""
    filters = []
    if search:
        filters.append(Document.filename.contains(search))

    total = db.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
    docs = db.scalars(
        select(Document)
        .where(*filters)
        .order_by(Document.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return DocumentListResponse(
        total=total,
        items=[DocumentOut.from_doc(d) for d in docs],
    )


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    admin: Annotated[User, Depends(require_admin)],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
    kb_id: int | None = Query(default=None, description="目标知识库；缺省落到默认知识库"),
):
    """上传文档并触发入库流水线；只校验扩展名，路径用 basename 防目录穿越。"""
    filename = Path(file.filename or "").name
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in UPLOAD_EXTENSIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"仅支持上传：{', '.join(UPLOAD_EXTENSIONS)}"
        )
    if kb_id is not None:
        kb_svc.require_kb_write(db, admin, kb_id)
    content = await file.read(settings.max_upload_bytes + 1)
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件内容为空")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "文件超过上传大小限制")
    if not upload_limiter.allow(str(admin.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "上传过于频繁，请稍后再试")
    # 解析/切分/向量化含多次同步外部 HTTP 调用，放到线程池执行，避免阻塞事件循环
    with span("document.ingest", filename=filename, size=len(content), kb_id=kb_id):
        doc = await asyncio.to_thread(
            create_and_process,
            db,
            filename,
            content,
            uploaded_by=admin.id,
            kb_id=kb_id,
        )
    result = "success" if doc.status == "ready" else "failure"
    metrics.increment("document_uploads_total", {"result": result})
    record_audit(
        db,
        action="document.upload",
        result=result,
        resource_type="document",
        resource_id=doc.id,
        actor_id=admin.id,
        metadata={"filename": doc.filename, "status": doc.status, "error": doc.error[:200]},
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return DocumentOut.from_doc(doc)


@router.post("/analyze", response_model=DocumentAnalysisOut)
async def analyze_document(
    _: Annotated[User, Depends(require_admin)],
    file: UploadFile = File(...),
):
    """Parse and validate a document without indexing it or calling a model."""
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "文件超过上传大小限制")
    try:
        parsed = await asyncio.to_thread(parse_bytes, file.filename or "", content)
    except DocumentIntelligenceError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    payload = parsed.summary()
    payload["filename"] = parsed.filename
    payload["extension"] = parsed.extension
    payload["mime_type"] = parsed.mime_type
    payload["page_count"] = parsed.page_count
    payload["table_count"] = parsed.table_count
    payload["heading_count"] = parsed.heading_count
    payload["char_count"] = parsed.char_count
    payload["quality_score"] = parsed.quality_score
    payload["parser"] = parsed.parser
    payload["parser_version"] = parsed.parser_version
    payload["sha256"] = parsed.sha256
    payload["warnings"] = parsed.warnings
    payload["ocr_required"] = parsed.ocr_required
    payload["metadata"] = parsed.metadata
    return payload


@router.get("/{doc_id}/versions", response_model=list[DocumentVersionOut])
def list_document_versions(
    doc_id: int,
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文档不存在")
    versions = db.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc_id)
        .order_by(DocumentVersion.version_number.desc())
    ).all()
    return [DocumentVersionOut.from_version(version, doc.active_version_id) for version in versions]


@router.post("/{doc_id}/versions", response_model=DocumentOut)
async def upload_document_version(
    doc_id: int,
    admin: Annotated[User, Depends(require_admin)],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文档不存在")
    filename = Path(file.filename or "").name
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in UPLOAD_EXTENSIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"仅支持上传：{', '.join(UPLOAD_EXTENSIONS)}"
        )
    content = await file.read(settings.max_upload_bytes + 1)
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件内容为空")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "文件超过上传大小限制")
    if not upload_limiter.allow(str(admin.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "上传过于频繁，请稍后再试")
    with span("document.version.ingest", doc_id=doc_id, filename=filename):
        doc = await asyncio.to_thread(add_document_version, db, doc, filename, content)
    result = "success" if doc.status == "ready" else "failure"
    metrics.increment("document_version_uploads_total", {"result": result})
    record_audit(
        db,
        action="document.version.upload",
        result=result,
        resource_type="document",
        resource_id=doc_id,
        actor_id=admin.id,
        metadata={"filename": filename, "status": doc.status, "active_version_id": doc.active_version_id},
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return DocumentOut.from_doc(doc)


@router.post("/{doc_id}/versions/{version_id}/publish", response_model=DocumentOut)
def publish_existing_version(
    doc_id: int,
    version_id: int,
    admin: Annotated[User, Depends(require_admin)],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文档不存在")
    try:
        rollback_to_version(db, doc, version_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.refresh(doc)
    metrics.increment("document_publishes_total", {"result": "success"})
    record_audit(
        db,
        action="document.version.publish",
        resource_type="document",
        resource_id=doc_id,
        actor_id=admin.id,
        metadata={"version_id": version_id},
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return DocumentOut.from_doc(doc)


@router.post("/{doc_id}/reindex", response_model=DocumentOut)
def reindex_document(
    doc_id: int,
    admin: Annotated[User, Depends(require_admin)],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文档不存在")
    try:
        rebuild_index(db, doc)
    except (LookupError, ValueError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.refresh(doc)
    metrics.increment("document_reindex_total", {"result": "success"})
    record_audit(
        db,
        action="document.reindex",
        resource_type="document",
        resource_id=doc_id,
        actor_id=admin.id,
        metadata={"active_version_id": doc.active_version_id},
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return DocumentOut.from_doc(doc)


@router.delete("/{doc_id}", response_model=MessageResponse)
def delete_document(
    doc_id: int,
    admin: Annotated[User, Depends(require_admin)],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """删除指定文档：清理向量库、关系库记录与本地文件（仅管理员）。"""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "文档不存在")
    filename = doc.filename
    remove_document(db, doc)
    metrics.increment("document_deletes_total", {"result": "success"})
    record_audit(
        db,
        action="document.delete",
        resource_type="document",
        resource_id=doc_id,
        actor_id=admin.id,
        metadata={"filename": filename},
        client_ip=request.client.host if request.client else "",
        user_agent=request.headers.get("user-agent", ""),
    )
    return MessageResponse(message="文档已删除")
