"""Upload API.

POST /uploads          — 파일 저장 + row 생성 + BackgroundTasks 등록 + 201 응답.
GET  /uploads          — 목록 (status 필터 지원).
GET  /uploads/{id}     — 상세 (extraction_json, ocr_text 일부 포함).
GET  /uploads/{id}/status — 단순 status 조회.
POST /uploads/{id}/retry  — error / needs_review 상태 row 를 재처리.

라우터에는 OCR/LLM/Rule Engine 호출을 직접 박지 않는다. 모두 services 모듈에 위임한다.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.document_file import (
    ALL_FILE_STATUSES,
    DocumentFile,
    FILE_STATUS_UPLOADED,
)
from app.db.session import get_db
from app.services.extraction_service import reschedule, run_extraction_pipeline
from app.services.upload_service import UploadValidationError, create_upload


router = APIRouter(prefix="/uploads", tags=["uploads"])


# ---------- Response models ----------


class UploadSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    mime_type: str | None
    file_sha256: str | None
    file_size_bytes: int | None
    page_count: int | None
    upload_status: str
    uploaded_by: str | None
    created_at: datetime
    updated_at: datetime


class UploadDetail(UploadSummary):
    extraction_json: dict[str, Any] | None
    ocr_text_excerpt: str | None
    last_error: str | None

    @classmethod
    def from_model(cls, df: DocumentFile, *, excerpt_chars: int = 1500) -> "UploadDetail":
        text = df.ocr_text or None
        if text and len(text) > excerpt_chars:
            text = text[:excerpt_chars] + "\n...(truncated)"
        return cls(
            id=df.id,
            original_filename=df.original_filename,
            mime_type=df.mime_type,
            file_sha256=df.file_sha256,
            file_size_bytes=df.file_size_bytes,
            page_count=df.page_count,
            upload_status=df.upload_status,
            uploaded_by=df.uploaded_by,
            created_at=df.created_at,
            updated_at=df.updated_at,
            extraction_json=df.extraction_json,
            ocr_text_excerpt=text,
            last_error=df.last_error,
        )


class UploadStatus(BaseModel):
    id: int
    upload_status: str
    last_error: str | None
    updated_at: datetime


# ---------- Endpoints ----------


@router.post(
    "",
    response_model=UploadSummary,
    status_code=status.HTTP_201_CREATED,
)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    uploaded_by: str | None = None,
    session: Session = Depends(get_db),
) -> UploadSummary:
    data = await file.read()
    try:
        df = create_upload(
            session,
            original_filename=file.filename or "upload.bin",
            content_type=file.content_type,
            data=data,
            uploaded_by=uploaded_by,
        )
    except UploadValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    # dedup 경로(needs_review)는 OCR/LLM 스킵. 일반 'uploaded' 만 스케줄.
    # TODO(3차): Celery 전환 시 ``run_extraction_pipeline.delay(df.id)`` 로 교체.
    if df.upload_status == FILE_STATUS_UPLOADED:
        background_tasks.add_task(run_extraction_pipeline, df.id)

    return UploadSummary.model_validate(df)


@router.get("", response_model=list[UploadSummary])
def list_uploads(
    upload_status: str | None = Query(
        default=None,
        description=f"필터: {', '.join(ALL_FILE_STATUSES)}",
    ),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
) -> list[UploadSummary]:
    stmt = select(DocumentFile).order_by(DocumentFile.id.desc())
    if upload_status is not None:
        if upload_status not in ALL_FILE_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"unknown upload_status={upload_status!r}",
            )
        stmt = stmt.where(DocumentFile.upload_status == upload_status)
    rows = session.execute(stmt.limit(limit).offset(offset)).scalars().all()
    return [UploadSummary.model_validate(r) for r in rows]


@router.get("/{document_file_id}", response_model=UploadDetail)
def get_upload(document_file_id: int, session: Session = Depends(get_db)) -> UploadDetail:
    df = session.get(DocumentFile, document_file_id)
    if df is None:
        raise HTTPException(status_code=404, detail="document_file not found")
    return UploadDetail.from_model(df)


@router.get("/{document_file_id}/status", response_model=UploadStatus)
def get_upload_status(
    document_file_id: int, session: Session = Depends(get_db)
) -> UploadStatus:
    df = session.get(DocumentFile, document_file_id)
    if df is None:
        raise HTTPException(status_code=404, detail="document_file not found")
    return UploadStatus(
        id=df.id,
        upload_status=df.upload_status,
        last_error=df.last_error,
        updated_at=df.updated_at,
    )


@router.post(
    "/{document_file_id}/retry",
    response_model=UploadSummary,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_upload(
    document_file_id: int,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_db),
) -> UploadSummary:
    try:
        df = reschedule(session, document_file_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    background_tasks.add_task(run_extraction_pipeline, df.id)
    return UploadSummary.model_validate(df)
