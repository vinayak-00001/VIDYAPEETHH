from pathlib import Path
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_admin, get_optional_admin, get_storage
from app.core.config import get_settings
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    Branch,
    QuestionPaper,
    Semester,
    Subject,
    SubjectOffering,
)
from app.schemas.paper import QuestionPaperOut
from app.services.analytics import record_analytics_event
from app.services.storage import StorageBackend

router = APIRouter(tags=["papers"])

PDF_MAGIC_BYTES = b"%PDF-"


def _serialize_paper(paper: QuestionPaper) -> QuestionPaperOut:
    return QuestionPaperOut(
        id=paper.id,
        subject_id=paper.subject_id,
        subject_code=paper.subject_code,
        subject_name=paper.subject_name,
        branch_code=paper.branch.code,
        semester_number=paper.semester.number,
        exam_type=paper.exam_type,
        exam_year=paper.exam_year,
        session=paper.session,
        time_allotted=paper.time_allotted,
        full_marks=paper.full_marks,
        original_filename=paper.original_filename,
        file_size_bytes=paper.file_size_bytes,
        sha256_checksum=paper.sha256_checksum,
        page_count=paper.page_count,
        extraction_status=paper.extraction_status,
        is_published=paper.is_published,
        created_at=paper.created_at,
    )


async def _read_validated_pdf_bytes(file: UploadFile, max_bytes: int) -> bytes:
    """Read uploaded stream safely and verify PDF signature and byte size."""
    filename = Path(file.filename or "").name
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf files are accepted.",
        )

    chunks: list[bytes] = []
    total_size = 0
    chunk_size = 1024 * 256  # 256 KB

    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"PDF exceeds maximum allowed size of {max_bytes} bytes.",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    if len(data) < len(PDF_MAGIC_BYTES) or data[:5] != PDF_MAGIC_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid PDF document (invalid file signature).",
        )
    return data


@router.post(
    "/api/admin/papers/upload",
    response_model=QuestionPaperOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_question_paper(
    file: UploadFile = File(...),
    branch_code: str = Form(..., min_length=2, max_length=32),
    semester_number: int = Form(..., ge=1, le=8),
    subject_code: str = Form(..., min_length=2, max_length=32),
    subject_name: str = Form(..., min_length=2, max_length=255),
    exam_type: str = Form(..., min_length=2, max_length=64),
    exam_year: int = Form(..., ge=1990, le=2100),
    session: str | None = Form(default=None, max_length=64),
    time_allotted: str | None = Form(default=None, max_length=64),
    full_marks: int | None = Form(default=None, ge=1, le=500),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    current_admin: AdminUser = Depends(get_current_admin),
) -> QuestionPaperOut:
    """Validate and store an original MAKAUT question-paper PDF with preserved metadata."""
    settings = get_settings()
    pdf_bytes = await _read_validated_pdf_bytes(file, settings.max_pdf_upload_bytes)

    normalized_branch = branch_code.strip().upper()
    branch = db.scalar(select(Branch).where(Branch.code == normalized_branch))
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown branch '{normalized_branch}'. Add the branch first.",
        )

    semester = db.scalar(select(Semester).where(Semester.number == semester_number))
    if not semester:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown semester '{semester_number}'.",
        )

    stored = storage.save_pdf(pdf_bytes, prefix="papers")

    duplicate = db.scalar(
        select(QuestionPaper).where(
            QuestionPaper.sha256_checksum == stored.sha256_checksum
        )
    )
    if duplicate:
        storage.delete(stored.storage_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This exact PDF has already been uploaded (paper id: {duplicate.id}).",
        )

    normalized_subject_code = subject_code.strip().upper()
    compact_subject_code = re.sub(r"\s+", "", normalized_subject_code)
    matched_subject = db.scalar(
        select(Subject).where(
            func.replace(func.upper(Subject.official_code), " ", "") == compact_subject_code
        )
    )
    if not matched_subject:
        offering = db.scalar(
            select(SubjectOffering).where(
                func.replace(func.upper(SubjectOffering.offering_code), " ", "")
                == compact_subject_code
            )
        )
        if offering:
            matched_subject = db.scalar(
                select(Subject).where(Subject.id == offering.subject_id)
            )

    raw_name = Path(file.filename or "paper.pdf").name
    safe_original_name = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_name)[:255] or "paper.pdf"
    paper = QuestionPaper(
        subject_id=matched_subject.id if matched_subject else None,
        subject_code=normalized_subject_code,
        subject_name=subject_name.strip(),
        branch_id=branch.id,
        semester_id=semester.id,
        exam_type=exam_type.strip(),
        exam_year=exam_year,
        session=session.strip() if session else None,
        time_allotted=time_allotted.strip() if time_allotted else None,
        full_marks=full_marks,
        original_filename=safe_original_name,
        storage_key=stored.storage_key,
        file_size_bytes=stored.size_bytes,
        sha256_checksum=stored.sha256_checksum,
        extraction_status="uploaded",
        is_published=False,
        uploaded_by_admin_id=current_admin.id,
    )
    db.add(paper)
    db.commit()

    created = db.scalar(
        select(QuestionPaper)
        .options(
            selectinload(QuestionPaper.branch),
            selectinload(QuestionPaper.semester),
        )
        .where(QuestionPaper.id == paper.id)
    )
    assert created is not None
    return _serialize_paper(created)


@router.get("/api/admin/papers", response_model=list[QuestionPaperOut])
def list_admin_papers(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> list[QuestionPaperOut]:
    papers = db.scalars(
        select(QuestionPaper)
        .options(
            selectinload(QuestionPaper.branch),
            selectinload(QuestionPaper.semester),
        )
        .order_by(QuestionPaper.created_at.desc())
    ).all()
    return [_serialize_paper(p) for p in papers]


@router.patch("/api/admin/papers/{paper_id}/publish", response_model=QuestionPaperOut)
def set_paper_publish_state(
    paper_id: uuid.UUID,
    is_published: bool = Query(...),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> QuestionPaperOut:
    paper = db.scalar(
        select(QuestionPaper)
        .options(
            selectinload(QuestionPaper.branch),
            selectinload(QuestionPaper.semester),
        )
        .where(QuestionPaper.id == paper_id)
    )
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    paper.is_published = is_published
    db.commit()
    db.refresh(paper)
    return _serialize_paper(paper)


@router.get("/api/papers", response_model=list[QuestionPaperOut])
def list_published_papers(
    branch: str | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=8),
    subject_code: str | None = Query(default=None),
    exam_type: str | None = Query(default=None),
    exam_year: int | None = Query(default=None, ge=1990, le=2100),
    db: Session = Depends(get_db),
) -> list[QuestionPaperOut]:
    stmt = (
        select(QuestionPaper)
        .options(
            selectinload(QuestionPaper.branch),
            selectinload(QuestionPaper.semester),
        )
        .where(QuestionPaper.is_published.is_(True))
        .order_by(QuestionPaper.exam_year.desc(), QuestionPaper.created_at.desc())
    )

    if branch:
        stmt = stmt.join(QuestionPaper.branch).where(Branch.code == branch.strip().upper())
    if semester is not None:
        stmt = stmt.join(QuestionPaper.semester).where(Semester.number == semester)
    if subject_code:
        compact_filter = re.sub(r"\s+", "", subject_code.strip().upper())
        stmt = stmt.where(
            func.replace(func.upper(QuestionPaper.subject_code), " ", "") == compact_filter
        )
    if exam_type:
        stmt = stmt.where(QuestionPaper.exam_type == exam_type.strip())
    if exam_year is not None:
        stmt = stmt.where(QuestionPaper.exam_year == exam_year)

    papers = db.scalars(stmt).all()
    return [_serialize_paper(p) for p in papers]


@router.get("/api/papers/{paper_id}", response_model=QuestionPaperOut)
def get_paper_metadata(
    paper_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> QuestionPaperOut:
    paper = db.scalar(
        select(QuestionPaper)
        .options(
            selectinload(QuestionPaper.branch),
            selectinload(QuestionPaper.semester),
        )
        .where(QuestionPaper.id == paper_id)
    )
    if not paper or (not paper.is_published and not current_admin):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")
    if not current_admin:
        record_analytics_event(
            db=db,
            request=request,
            event_type="paper_view",
            entity_type="question_paper",
            entity_id=str(paper.id),
        )
    return _serialize_paper(paper)


@router.get("/api/papers/{paper_id}/pdf")
def download_original_paper_pdf(
    paper_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=False),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> FileResponse:
    paper = db.scalar(select(QuestionPaper).where(QuestionPaper.id == paper_id))
    if not paper or (not paper.is_published and not current_admin):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    try:
        file_path = storage.get_file_path(paper.storage_key)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF file is missing.",
        ) from exc

    if not current_admin and download:
        record_analytics_event(
            db=db,
            request=request,
            event_type="paper_download",
            entity_type="question_paper",
            entity_id=str(paper.id),
        )

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{paper.original_filename}"'
        },
    )
