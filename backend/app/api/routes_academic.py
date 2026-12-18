from pathlib import Path
import re
import uuid
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import get_current_admin, get_optional_admin, get_storage
from app.api.routes_papers import _read_validated_pdf_bytes
from app.core.config import get_settings
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    Branch,
    QuestionPaper,
    Semester,
    Subject,
    SubjectOffering,
    SyllabusTopic,
    SyllabusVersion,
)
from app.services.pdf_extractor import (
    InvalidImageError,
    OcrUnavailableError,
    PdfPageLimitExceededError,
    extract_images_and_build_pdf,
    extract_pdf_pages,
)
from app.services.semester_syllabus_extractor import (
    normalize_subject_code,
    parse_multi_subject_syllabus_pages,
    parse_syllabus_modules_from_text,
)
from app.services.storage import StorageBackend, StorageError
from app.services.vision_extractor import VisionExtractionError, get_vision_extractor
from app.schemas.academic import (
    ApprovedSemesterSubjectResult,
    BranchCreate,
    BranchOut,
    ExtractedSemesterSubjectDraft,
    SemesterOut,
    SemesterSyllabusApproveRequest,
    SemesterSyllabusApproveResponse,
    SemesterSyllabusExtractionResponse,
    SubjectCreate,
    SubjectOfferingOut,
    SubjectOut,
    SyllabusTopicIn,
    SyllabusTopicOut,
    SyllabusTopicUpdate,
    SyllabusVersionCreate,
    SyllabusVersionOut,
)

router = APIRouter(tags=["academic"])
logger = logging.getLogger("vidyapeethh.academic")


def _serialize_subject(subject: Subject, stored_papers_count: int = 0) -> SubjectOut:
    return SubjectOut(
        id=subject.id,
        official_code=subject.official_code,
        official_name=subject.official_name,
        needs_review=subject.needs_review,
        stored_papers_count=stored_papers_count,
        offerings=[
            SubjectOfferingOut(
                id=o.id,
                branch_code=o.branch.code,
                semester_number=o.semester.number,
                offering_code=o.offering_code,
            )
            for o in subject.offerings
        ],
    )


def _published_paper_count_subquery():
    return (
        select(func.count(QuestionPaper.id))
        .where(
            QuestionPaper.subject_id == Subject.id,
            QuestionPaper.is_published.is_(True),
        )
        .correlate(Subject)
        .scalar_subquery()
    )


def _load_subject_with_count(
    db: Session,
    code: str,
    *,
    include_active_syllabus: bool = False,
) -> tuple[Subject, int] | None:
    """Resolve subject by official or offering code with offerings and published paper count in 1 SQL query."""
    normalized = code.strip().upper()
    target_id_subq = (
        select(Subject.id)
        .where(
            (Subject.official_code == normalized)
            | exists(
                select(SubjectOffering.id).where(
                    SubjectOffering.subject_id == Subject.id,
                    SubjectOffering.offering_code == normalized,
                )
            )
        )
        .order_by((Subject.official_code == normalized).desc())
        .limit(1)
        .scalar_subquery()
    )
    options = [
        joinedload(Subject.offerings).joinedload(SubjectOffering.branch),
        joinedload(Subject.offerings).joinedload(SubjectOffering.semester),
    ]
    if include_active_syllabus:
        options.append(
            joinedload(
                Subject.syllabus_versions.and_(SyllabusVersion.is_active.is_(True))
            ).joinedload(SyllabusVersion.topics)
        )
    row = (
        db.execute(
            select(Subject, _published_paper_count_subquery())
            .options(*options)
            .where(Subject.id == target_id_subq)
        )
        .unique()
        .first()
    )
    if row is None:
        return None
    return row[0], int(row[1] or 0)


@router.get("/api/branches", response_model=list[BranchOut])
def list_branches(db: Session = Depends(get_db)) -> list[Branch]:
    return list(db.scalars(select(Branch).order_by(Branch.code)).all())


@router.post("/api/admin/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> Branch:
    code = payload.code.strip().upper()
    existing = db.scalar(select(Branch).where(Branch.code == code))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Branch '{code}' already exists.",
        )
    branch = Branch(code=code, name=payload.name.strip())
    db.add(branch)
    db.commit()
    db.refresh(branch)
    return branch


@router.get("/api/semesters", response_model=list[SemesterOut])
def list_semesters(db: Session = Depends(get_db)) -> list[Semester]:
    return list(db.scalars(select(Semester).order_by(Semester.number)).all())


@router.get("/api/subjects", response_model=list[SubjectOut])
def list_subjects(
    branch: str | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=8),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SubjectOut]:
    stmt = (
        select(Subject, _published_paper_count_subquery())
        .options(
            joinedload(Subject.offerings).joinedload(SubjectOffering.branch),
            joinedload(Subject.offerings).joinedload(SubjectOffering.semester),
        )
        .order_by(Subject.official_code)
    )

    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Subject.official_code.ilike(pattern),
                Subject.official_name.ilike(pattern),
            )
        )

    rows = db.execute(stmt).unique().all()

    if branch or semester is not None:
        branch_upper = branch.strip().upper() if branch else None
        filtered: list[tuple[Subject, int]] = []
        for subject, paper_count in rows:
            has_match = any(
                (not branch_upper or o.branch.code.upper() == branch_upper)
                and (semester is None or o.semester.number == semester)
                for o in subject.offerings
            )
            if has_match:
                filtered.append((subject, int(paper_count or 0)))
        return [_serialize_subject(s, cnt) for s, cnt in filtered]

    return [_serialize_subject(s, int(cnt or 0)) for s, cnt in rows]


@router.get("/api/subjects/{code}", response_model=SubjectOut)
def get_subject(code: str, db: Session = Depends(get_db)) -> SubjectOut:
    loaded = _load_subject_with_count(db, code)
    if not loaded:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
    subject, paper_count = loaded
    return _serialize_subject(subject, paper_count)


@router.post("/api/admin/subjects", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> SubjectOut:
    code = payload.official_code.strip().upper()
    existing = db.scalar(select(Subject).where(Subject.official_code == code))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subject '{code}' already exists.",
        )

    subject = Subject(
        official_code=code,
        official_name=payload.official_name.strip(),
        needs_review=payload.needs_review,
    )
    db.add(subject)
    db.flush()

    seen_offerings: set[tuple[int, int]] = set()
    for offering_in in payload.offerings:
        branch_code = offering_in.branch_code.strip().upper()
        branch = db.scalar(select(Branch).where(Branch.code == branch_code))
        if not branch:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown branch '{branch_code}'.",
            )
        semester = db.scalar(
            select(Semester).where(Semester.number == offering_in.semester_number)
        )
        if not semester:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown semester '{offering_in.semester_number}'.",
            )
        pair = (branch.id, semester.id)
        if pair in seen_offerings:
            continue
        seen_offerings.add(pair)
        db.add(
            SubjectOffering(
                subject_id=subject.id,
                branch_id=branch.id,
                semester_id=semester.id,
                offering_code=(
                    offering_in.offering_code.strip().upper()
                    if offering_in.offering_code
                    else None
                ),
            )
        )

    db.commit()
    return get_subject(code, db)


@router.post(
    "/api/admin/subjects/{code}/syllabi",
    response_model=SyllabusVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_syllabus_version(
    code: str,
    payload: SyllabusVersionCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> SyllabusVersion:
    subject = db.scalar(select(Subject).where(Subject.official_code == code.strip().upper()))
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    if not payload.topics and not (payload.raw_text and payload.raw_text.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide either syllabus topics or syllabus text.",
        )

    version = SyllabusVersion(
        subject_id=subject.id,
        version_label=payload.version_label.strip(),
        effective_year=payload.effective_year,
        is_active=payload.is_active,
    )
    db.add(version)
    db.flush()

    if payload.topics:
        for topic_in in payload.topics:
            db.add(
                SyllabusTopic(
                    syllabus_version_id=version.id,
                    module_number=topic_in.module_number,
                    title=topic_in.title.strip(),
                    description=topic_in.description.strip() if topic_in.description else None,
                )
            )
    else:
        parsed_modules = parse_syllabus_modules_from_text(payload.raw_text or "")
        for mod_num, title, desc in parsed_modules:
            db.add(
                SyllabusTopic(
                    syllabus_version_id=version.id,
                    module_number=mod_num,
                    title=title,
                    description=desc,
                )
            )

    db.commit()
    return db.scalar(
        select(SyllabusVersion)
        .options(selectinload(SyllabusVersion.topics))
        .where(SyllabusVersion.id == version.id)
    )


def _serialize_syllabus_version(
    sv: SyllabusVersion, *, include_storage_key: bool = True
) -> SyllabusVersionOut:
    return SyllabusVersionOut(
        id=sv.id,
        subject_id=sv.subject_id,
        version_label=sv.version_label,
        effective_year=sv.effective_year,
        is_active=sv.is_active,
        source_pdf_storage_key=sv.source_pdf_storage_key if include_storage_key else None,
        topics=sv.topics,
    )


@router.get("/api/subjects/{code}/syllabi", response_model=list[SyllabusVersionOut])
def list_subject_syllabi(
    code: str,
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> list[SyllabusVersionOut]:
    """List syllabus versions and module topics for a subject."""
    subject = db.scalar(select(Subject).where(Subject.official_code == code.strip().upper()))
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    versions = list(
        db.scalars(
            select(SyllabusVersion)
            .options(selectinload(SyllabusVersion.topics))
            .where(SyllabusVersion.subject_id == subject.id)
            .order_by(SyllabusVersion.created_at.desc())
        ).all()
    )
    return [
        _serialize_syllabus_version(v, include_storage_key=(current_admin is not None))
        for v in versions
    ]


ALLOWED_SYLLABUS_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_SYLLABUS_IMAGE_MIMES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}
MAX_SYLLABUS_IMAGES = 10


async def _read_validated_image_bytes(
    files: list[UploadFile],
    max_total_bytes: int,
) -> list[bytes]:
    """Validate uploaded screenshot image extensions/MIME and enforce cumulative size bounds."""
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least one syllabus screenshot image.",
        )
    if len(files) > MAX_SYLLABUS_IMAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"At most {MAX_SYLLABUS_IMAGES} screenshots can be uploaded at once.",
        )

    payloads: list[bytes] = []
    cumulative_size = 0
    chunk_size = 1024 * 256

    for upload in files:
        filename = Path(upload.filename or "").name
        suffix = Path(filename).suffix.lower()
        content_type = (upload.content_type or "").lower()
        if suffix not in ALLOWED_SYLLABUS_IMAGE_EXTENSIONS and content_type not in ALLOWED_SYLLABUS_IMAGE_MIMES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only .png, .jpg, .jpeg, and .webp screenshot files are accepted.",
            )

        chunks: list[bytes] = []
        while True:
            chunk = await upload.read(chunk_size)
            if not chunk:
                break
            cumulative_size += len(chunk)
            if cumulative_size > max_total_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Uploaded screenshots exceed maximum allowed size of {max_total_bytes} bytes.",
                )
            chunks.append(chunk)

        payload = b"".join(chunks)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded file '{filename or 'image'}' is empty.",
            )
        payloads.append(payload)

    return payloads


def _persist_extracted_syllabus(
    db: Session,
    *,
    subject_id: uuid.UUID,
    version_label: str,
    effective_year: int | None,
    is_active: bool,
    storage_key: str,
    full_text: str,
) -> SyllabusVersion:
    """Split extracted syllabus text into modules and persist SyllabusVersion + topics."""
    modules = parse_syllabus_modules_from_text(full_text)
    version = SyllabusVersion(
        subject_id=subject_id,
        version_label=version_label.strip(),
        effective_year=effective_year,
        is_active=is_active,
        source_pdf_storage_key=storage_key,
    )
    db.add(version)
    db.flush()

    for mod_num, title, desc in modules:
        db.add(
            SyllabusTopic(
                syllabus_version_id=version.id,
                module_number=mod_num,
                title=title,
                description=desc,
            )
        )

    db.commit()
    created = db.scalar(
        select(SyllabusVersion)
        .options(selectinload(SyllabusVersion.topics))
        .where(SyllabusVersion.id == version.id)
    )
    assert created is not None
    return created


@router.post(
    "/api/admin/subjects/{code}/syllabi/upload-pdf",
    response_model=SyllabusVersionOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_syllabus_pdf(
    code: str,
    file: UploadFile = File(...),
    version_label: str = Form(..., min_length=2, max_length=64),
    effective_year: int | None = Form(default=None, ge=2000, le=2100),
    is_active: bool = Form(default=True),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> SyllabusVersion:
    """Upload a MAKAUT syllabus PDF, extract module topics, and persist SyllabusVersion."""
    subject = db.scalar(select(Subject).where(Subject.official_code == code.strip().upper()))
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    settings = get_settings()
    pdf_bytes = await _read_validated_pdf_bytes(
        file, settings.max_pdf_upload_bytes, max_pages=settings.max_syllabus_pdf_pages
    )
    stored = storage.save_pdf(pdf_bytes, prefix="syllabi")

    try:
        vision_provider = get_vision_extractor(settings)
    except VisionExtractionError:
        vision_provider = None

    try:
        with storage.open_local_pdf(stored.storage_key) as file_path:
            extraction = extract_pdf_pages(
                file_path,
                vision_provider=vision_provider,
                document_purpose="syllabus",
                max_pages=settings.max_syllabus_pdf_pages,
            )
    except OcrUnavailableError as exc:
        logger.warning("OCR unavailable during syllabus PDF upload: %s", exc)
        storage.delete(stored.storage_key)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document OCR service is temporarily unavailable.",
        ) from exc
    except PdfPageLimitExceededError as exc:
        storage.delete(stored.storage_key)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except Exception:
        storage.delete(stored.storage_key)
        raise

    full_text = "\n".join(p.raw_text for p in extraction.pages if p.raw_text)
    try:
        return _persist_extracted_syllabus(
            db,
            subject_id=subject.id,
            version_label=version_label,
            effective_year=effective_year,
            is_active=is_active,
            storage_key=stored.storage_key,
            full_text=full_text,
        )
    except Exception:
        storage.delete(stored.storage_key)
        raise


@router.post(
    "/api/admin/subjects/{code}/syllabi/upload-images",
    response_model=SyllabusVersionOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_syllabus_images(
    code: str,
    files: list[UploadFile] = File(...),
    version_label: str = Form(..., min_length=2, max_length=64),
    effective_year: int | None = Form(default=None, ge=2000, le=2100),
    is_active: bool = Form(default=True),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> SyllabusVersion:
    """Upload 1+ syllabus screenshots (PNG/JPG/WebP), run OCR, and persist SyllabusVersion."""
    subject = db.scalar(select(Subject).where(Subject.official_code == code.strip().upper()))
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    settings = get_settings()
    image_payloads = await _read_validated_image_bytes(files, settings.max_pdf_upload_bytes)

    try:
        vision_provider = get_vision_extractor(settings)
    except VisionExtractionError:
        vision_provider = None

    try:
        combined_pdf_bytes, extraction = extract_images_and_build_pdf(
            image_payloads,
            vision_provider=vision_provider,
        )
    except InvalidImageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OcrUnavailableError as exc:
        logger.warning("OCR unavailable during syllabus image upload: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document OCR service is temporarily unavailable.",
        ) from exc

    full_text = "\n".join(p.raw_text for p in extraction.pages if p.raw_text).strip()
    if not full_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No readable text could be extracted from the uploaded screenshot(s). Try a clearer crop or paste the syllabus modules.",
        )

    stored = storage.save_pdf(combined_pdf_bytes, prefix="syllabi")
    return _persist_extracted_syllabus(
        db,
        subject_id=subject.id,
        version_label=version_label,
        effective_year=effective_year,
        is_active=is_active,
        storage_key=stored.storage_key,
        full_text=full_text,
    )


@router.delete(
    "/api/admin/syllabi/{syllabus_version_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_syllabus_version(
    syllabus_version_id: uuid.UUID,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> None:
    """Delete an uploaded syllabus version, its topics, and its stored PDF if present."""
    version = db.scalar(
        select(SyllabusVersion).where(SyllabusVersion.id == syllabus_version_id)
    )
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Syllabus version not found.",
        )

    storage_key = version.source_pdf_storage_key
    db.delete(version)
    db.commit()

    if storage_key:
        remaining = db.scalar(
            select(func.count(SyllabusVersion.id)).where(
                SyllabusVersion.source_pdf_storage_key == storage_key
            )
        )
        if not remaining:
            try:
                storage.delete(storage_key)
            except ValueError:
                pass


@router.get("/api/admin/syllabi/{syllabus_version_id}/pdf")
def download_syllabus_source_pdf(
    syllabus_version_id: uuid.UUID,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> Response:
    """Stream the preserved source PDF for an uploaded syllabus version."""
    version = db.scalar(
        select(SyllabusVersion).where(SyllabusVersion.id == syllabus_version_id)
    )
    if not version or not version.source_pdf_storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored syllabus PDF not found.",
        )

    headers = {
        "Content-Disposition": 'inline; filename="syllabus.pdf"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
    try:
        if hasattr(storage, "get_file_path"):
            file_path = storage.get_file_path(version.source_pdf_storage_key)
            return FileResponse(path=file_path, media_type="application/pdf", headers=headers)
        pdf_bytes = storage.read_bytes(version.source_pdf_storage_key)
        return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored syllabus PDF file is missing.",
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stored syllabus PDF service is temporarily unavailable.",
        ) from exc


@router.post(
    "/api/admin/syllabi/extract-semester",
    response_model=SemesterSyllabusExtractionResponse,
)
async def extract_whole_semester_syllabus(
    files: list[UploadFile] = File(...),
    branch_code: str = Form(..., min_length=2, max_length=32),
    semester_number: int = Form(..., ge=1, le=8),
    version_label: str = Form(default="MAKAUT R23", min_length=2, max_length=64),
    effective_year: int | None = Form(default=None, ge=2000, le=2100),
    exclude_labs: bool = Form(default=True),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> SemesterSyllabusExtractionResponse:
    """Extract & segment multiple subjects from a whole-semester syllabus PDF/screenshots for review."""
    norm_branch = branch_code.strip().upper()
    if not db.scalar(select(Branch).where(Branch.code == norm_branch)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown branch '{norm_branch}'.")
    if not db.scalar(select(Semester).where(Semester.number == semester_number)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown semester '{semester_number}'.")

    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select a PDF or screenshot(s).")

    first_name = (files[0].filename or "").lower()
    is_single_pdf = len(files) == 1 and (
        first_name.endswith(".pdf") or (files[0].content_type or "").lower() == "application/pdf"
    )

    settings = get_settings()
    try:
        vision_provider = get_vision_extractor(settings)
    except VisionExtractionError:
        vision_provider = None

    if is_single_pdf:
        pdf_bytes = await _read_validated_pdf_bytes(
            files[0], settings.max_pdf_upload_bytes, max_pages=settings.max_syllabus_pdf_pages
        )
        stored = storage.save_pdf(pdf_bytes, prefix="syllabi")
        try:
            with storage.open_local_pdf(stored.storage_key) as file_path:
                extraction = extract_pdf_pages(
                    file_path,
                    vision_provider=vision_provider,
                    document_purpose="syllabus",
                    max_pages=settings.max_syllabus_pdf_pages,
                )
        except OcrUnavailableError as exc:
            logger.warning("OCR unavailable during whole-semester PDF extraction: %s", exc)
            storage.delete(stored.storage_key)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Document OCR service is temporarily unavailable.",
            ) from exc
        except PdfPageLimitExceededError as exc:
            storage.delete(stored.storage_key)
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        except Exception:
            storage.delete(stored.storage_key)
            raise
    else:
        image_payloads = await _read_validated_image_bytes(files, settings.max_pdf_upload_bytes)
        try:
            combined_pdf_bytes, extraction = extract_images_and_build_pdf(
                image_payloads,
                vision_provider=vision_provider,
            )
        except InvalidImageError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except OcrUnavailableError as exc:
            logger.warning("OCR unavailable during whole-semester image extraction: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Document OCR service is temporarily unavailable.",
            ) from exc
        stored = storage.save_pdf(combined_pdf_bytes, prefix="syllabi")

    parsed_subjects = parse_multi_subject_syllabus_pages(
        extraction.pages,
        exclude_labs=exclude_labs,
    )
    if not parsed_subjects:
        storage.delete(stored.storage_key)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No readable syllabus content could be extracted from the uploaded file(s).",
        )

    all_subjects = list(
        db.scalars(select(Subject).options(selectinload(Subject.offerings))).all()
    )
    by_code: dict[str, Subject] = {}
    for subj in all_subjects:
        by_code[subj.official_code.upper()] = subj
        for off in subj.offerings:
            if off.offering_code:
                by_code[off.offering_code.upper()] = subj

    drafts: list[ExtractedSemesterSubjectDraft] = []
    for item in parsed_subjects:
        matched = by_code.get(item.subject_code.upper())
        warnings = list(item.warnings)
        if matched:
            warnings.append(
                f"Matches existing subject {matched.official_code} ({matched.official_name}); approving will attach a new offering/syllabus version."
            )
        drafts.append(
            ExtractedSemesterSubjectDraft(
                subject_code=item.subject_code,
                subject_name=item.subject_name,
                offering_code=None,
                existing_subject_id=matched.id if matched else None,
                modules=[
                    SyllabusTopicIn(
                        module_number=m.module_number,
                        title=m.title,
                        description=m.description,
                    )
                    for m in item.modules
                ],
                source_pages=item.source_pages,
                warnings=warnings,
            )
        )

    return SemesterSyllabusExtractionResponse(
        source_pdf_storage_key=stored.storage_key,
        page_count=extraction.page_count,
        document_classification=extraction.document_classification,
        branch_code=norm_branch,
        semester_number=semester_number,
        version_label=version_label.strip(),
        effective_year=effective_year,
        subjects=drafts,
    )


@router.post(
    "/api/admin/syllabi/approve-semester",
    response_model=SemesterSyllabusApproveResponse,
    status_code=status.HTTP_201_CREATED,
)
def approve_whole_semester_syllabus(
    payload: SemesterSyllabusApproveRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> SemesterSyllabusApproveResponse:
    """Approve & persist reviewed multi-subject whole-semester syllabus extraction."""
    norm_branch = payload.branch_code.strip().upper()
    branch = db.scalar(select(Branch).where(Branch.code == norm_branch))
    if not branch:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown branch '{norm_branch}'.")
    semester = db.scalar(select(Semester).where(Semester.number == payload.semester_number))
    if not semester:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown semester '{payload.semester_number}'.")

    saved_results: list[ApprovedSemesterSubjectResult] = []
    for item in payload.subjects:
        norm_code = normalize_subject_code(item.subject_code)
        alt_code = normalize_subject_code(item.offering_code) if item.offering_code else None
        if norm_code.startswith("UNASSIGNED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Replace placeholder code '{norm_code}' with an official MAKAUT code before approving.",
            )

        subject = db.scalar(
            select(Subject)
            .options(
                selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
                selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
            )
            .where(Subject.official_code == norm_code)
        )
        if not subject:
            off_match = db.scalar(
                select(SubjectOffering).where(SubjectOffering.offering_code == norm_code)
            )
            if off_match:
                subject = db.scalar(
                    select(Subject)
                    .options(
                        selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
                        selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
                    )
                    .where(Subject.id == off_match.subject_id)
                )

        created_subject = False
        if not subject:
            subject = Subject(
                official_code=norm_code,
                official_name=item.subject_name.strip(),
                needs_review=item.needs_review,
            )
            db.add(subject)
            db.flush()
            created_subject = True

        existing_offering = db.scalar(
            select(SubjectOffering).where(
                SubjectOffering.subject_id == subject.id,
                SubjectOffering.branch_id == branch.id,
                SubjectOffering.semester_id == semester.id,
            )
        )
        created_offering = False
        if not existing_offering:
            db.add(
                SubjectOffering(
                    subject_id=subject.id,
                    branch_id=branch.id,
                    semester_id=semester.id,
                    offering_code=alt_code,
                )
            )
            db.flush()
            created_offering = True
        elif alt_code and not existing_offering.offering_code:
            existing_offering.offering_code = alt_code

        version = SyllabusVersion(
            subject_id=subject.id,
            version_label=payload.version_label.strip(),
            effective_year=payload.effective_year,
            is_active=payload.is_active,
            source_pdf_storage_key=payload.source_pdf_storage_key,
        )
        db.add(version)
        db.flush()

        for mod in item.modules:
            db.add(
                SyllabusTopic(
                    syllabus_version_id=version.id,
                    module_number=mod.module_number,
                    title=mod.title.strip()[:255],
                    description=mod.description.strip() if mod.description else None,
                )
            )

        db.flush()
        reloaded_subj = db.scalar(
            select(Subject)
            .options(
                selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
                selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
            )
            .where(Subject.id == subject.id)
        )
        reloaded_syl = db.scalar(
            select(SyllabusVersion)
            .options(selectinload(SyllabusVersion.topics))
            .where(SyllabusVersion.id == version.id)
        )
        assert reloaded_subj is not None and reloaded_syl is not None
        saved_results.append(
            ApprovedSemesterSubjectResult(
                subject=_serialize_subject(reloaded_subj, 0),
                syllabus=SyllabusVersionOut.model_validate(reloaded_syl),
                created_subject=created_subject,
                created_offering=created_offering,
            )
        )

    db.commit()
    return SemesterSyllabusApproveResponse(
        approved_count=len(saved_results),
        results=saved_results,
    )


@router.delete(
    "/api/admin/syllabi/draft-file",
    status_code=status.HTTP_204_NO_CONTENT,
)
def discard_unapproved_syllabus_draft(
    storage_key: str = Query(..., min_length=5, max_length=255),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> None:
    """Clean up an unreferenced temporary syllabus PDF if an admin discards a whole-semester preview."""
    if not storage_key.startswith("syllabi/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid syllabus storage key.")
    in_use = db.scalar(
        select(func.count(SyllabusVersion.id)).where(
            SyllabusVersion.source_pdf_storage_key == storage_key
        )
    )
    if not in_use:
        try:
            storage.delete(storage_key)
        except ValueError:
            pass


@router.patch(
    "/api/admin/syllabi/topics/{topic_id}",
    response_model=SyllabusTopicOut,
)
def update_syllabus_topic(
    topic_id: uuid.UUID,
    payload: SyllabusTopicUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> SyllabusTopic:
    """Update a syllabus module title, number, or full description."""
    topic = db.scalar(select(SyllabusTopic).where(SyllabusTopic.id == topic_id))
    if not topic:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Syllabus topic not found.",
        )

    if payload.module_number is not None:
        topic.module_number = payload.module_number
    if payload.title is not None:
        topic.title = payload.title.strip()
    if payload.description is not None:
        topic.description = payload.description.strip() or None

    db.commit()
    db.refresh(topic)
    return topic
