import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_optional_admin, get_storage
from app.core.config import get_settings
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    DocumentPageExtraction,
    ExtractedQuestion,
    QuestionPaper,
)
from app.schemas.paper import (
    ExtractedQuestionOut,
    ExtractedQuestionUpdate,
    ExtractionRunResponse,
)
from app.services.pdf_extractor import (
    ExtractedPageText,
    OcrUnavailableError,
    PdfPageLimitExceededError,
    extract_pdf_pages,
)
from app.services.question_parser import parse_questions_from_pages
from app.services.storage import StorageBackend
from app.services.vision_extractor import get_vision_extractor

router = APIRouter(tags=["questions"])
logger = logging.getLogger("vidyapeethh.questions")


@router.post(
    "/api/admin/papers/{paper_id}/extract",
    response_model=ExtractionRunResponse,
)
def extract_paper_questions(
    paper_id: uuid.UUID,
    force: bool = Query(
        default=False,
        description="If true, replace unverified draft questions with a fresh extraction.",
    ),
    reprocess_pages: list[int] | None = Query(
        default=None,
        description="Optional 1-indexed page numbers to bypass page cache and re-run extraction on.",
    ),
    clear_cache: bool = Query(
        default=False,
        description="If true, clear cached page extraction results for this PDF before running.",
    ),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> ExtractionRunResponse:
    """Classify pages, run cached PyMuPDF/Vision/OCR extraction, normalize, and validate."""
    paper = db.scalar(select(QuestionPaper).where(QuestionPaper.id == paper_id))
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    if not storage.exists(paper.storage_key):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF file is missing.",
        )

    existing_questions = list(
        db.scalars(
            select(ExtractedQuestion).where(
                ExtractedQuestion.question_paper_id == paper.id
            )
        ).all()
    )
    if existing_questions and not force:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Questions already extracted for this paper. Pass force=true to re-extract drafts.",
        )

    if existing_questions and force:
        has_verified = any(q.review_status == "verified" for q in existing_questions)
        if has_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot overwrite verified questions. Review or edit them individually.",
            )
        db.execute(
            delete(ExtractedQuestion).where(
                ExtractedQuestion.question_paper_id == paper.id
            )
        )

    paper.extraction_status = "extracting"
    db.commit()

    if clear_cache:
        db.execute(
            delete(DocumentPageExtraction).where(
                DocumentPageExtraction.sha256_checksum == paper.sha256_checksum
            )
        )
        db.commit()

    cached_rows = list(
        db.scalars(
            select(DocumentPageExtraction).where(
                DocumentPageExtraction.sha256_checksum == paper.sha256_checksum
            )
        ).all()
    )
    reprocess_set = set(reprocess_pages or [])
    cached_by_page = {
        row.page_number: ExtractedPageText(
            page_number=row.page_number,
            raw_text=row.raw_text,
            used_ocr=row.extraction_method != "pymupdf",
            ocr_confidence=row.ocr_confidence,
            page_classification=row.page_classification,
            extraction_method=row.extraction_method,
            structured_data=row.structured_json,
        )
        for row in cached_rows
    }
    cache_hits = sum(
        1
        for page_num in cached_by_page
        if page_num not in reprocess_set
    )

    try:
        vision_provider = get_vision_extractor()
    except Exception:
        vision_provider = None

    settings = get_settings()
    try:
        with storage.open_local_pdf(paper.storage_key) as pdf_path:
            extraction = extract_pdf_pages(
                pdf_path,
                vision_provider=vision_provider,
                cached_pages=cached_by_page,
                reprocess_pages=reprocess_set,
                max_pages=settings.max_pyq_pdf_pages,
            )
    except (FileNotFoundError, ValueError) as exc:
        paper.extraction_status = "failed"
        db.commit()
        if isinstance(exc, PdfPageLimitExceededError):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF file is missing.",
        ) from exc
    except OcrUnavailableError as exc:
        logger.warning("OCR unavailable during extraction for paper_id=%s: %s", paper.id, exc)
        paper.extraction_status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document OCR service is temporarily unavailable.",
        ) from exc
    except Exception as exc:
        logger.exception("PDF extraction failed for paper_id=%s (%s)", paper.id, type(exc).__name__)
        paper.extraction_status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to extract questions from PDF.",
        ) from exc

    # Persist/update per-page extraction cache so unchanged pages avoid redundant OCR/Vision calls
    existing_cache_map = {row.page_number: row for row in cached_rows}
    for page_item in extraction.pages:
        existing_entry = existing_cache_map.get(page_item.page_number)
        if existing_entry is None:
            db.add(
                DocumentPageExtraction(
                    sha256_checksum=paper.sha256_checksum,
                    page_number=page_item.page_number,
                    page_classification=page_item.page_classification,
                    extraction_method=page_item.extraction_method,
                    raw_text=page_item.raw_text,
                    structured_json=page_item.structured_data,
                    ocr_confidence=page_item.ocr_confidence,
                )
            )
        elif page_item.page_number in reprocess_set:
            existing_entry.page_classification = page_item.page_classification
            existing_entry.extraction_method = page_item.extraction_method
            existing_entry.raw_text = page_item.raw_text
            existing_entry.structured_json = page_item.structured_data
            existing_entry.ocr_confidence = page_item.ocr_confidence

    parsed = parse_questions_from_pages(extraction.pages)

    created_rows: list[ExtractedQuestion] = []
    for item in parsed:
        row = ExtractedQuestion(
            question_paper_id=paper.id,
            page_number=item.page_number,
            exam_group=item.exam_group,
            question_number=item.question_number,
            marks=item.marks,
            question_text=item.question_text,
            raw_extracted_text=item.question_text,
            extraction_method=item.extraction_method,
            validation_warnings=list(item.validation_warnings),
            ocr_confidence=item.ocr_confidence,
            review_status="needs_review",
            is_published=False,
        )
        db.add(row)
        created_rows.append(row)

    paper.page_count = extraction.page_count
    paper.extraction_status = "extracted"
    db.commit()

    for row in created_rows:
        db.refresh(row)

    ocr_pages = sum(1 for p in extraction.pages if p.used_ocr)
    return ExtractionRunResponse(
        paper_id=paper.id,
        page_count=extraction.page_count,
        ocr_pages=ocr_pages,
        cached_pages=min(cache_hits, extraction.page_count),
        document_classification=extraction.document_classification,
        extracted_count=len(created_rows),
        extraction_status=paper.extraction_status,
        questions=[ExtractedQuestionOut.model_validate(r) for r in created_rows],
    )


@router.get(
    "/api/admin/papers/{paper_id}/questions",
    response_model=list[ExtractedQuestionOut],
)
def list_admin_paper_questions(
    paper_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> list[ExtractedQuestionOut]:
    paper = db.scalar(select(QuestionPaper).where(QuestionPaper.id == paper_id))
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    rows = db.scalars(
        select(ExtractedQuestion)
        .where(ExtractedQuestion.question_paper_id == paper_id)
        .order_by(ExtractedQuestion.page_number, ExtractedQuestion.created_at)
    ).all()
    return [ExtractedQuestionOut.model_validate(r) for r in rows]


@router.patch(
    "/api/admin/questions/{question_id}",
    response_model=ExtractedQuestionOut,
)
def update_extracted_question(
    question_id: uuid.UUID,
    payload: ExtractedQuestionUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> ExtractedQuestionOut:
    """Allow an admin to correct OCR/extraction errors, update review status, and publish."""
    question = db.scalar(
        select(ExtractedQuestion).where(ExtractedQuestion.id == question_id)
    )
    if not question:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Extracted question not found."
        )

    if payload.page_number is not None:
        question.page_number = payload.page_number
    if payload.exam_group is not None:
        question.exam_group = payload.exam_group.strip().upper() or None
    if payload.question_number is not None:
        question.question_number = payload.question_number.strip()
    if payload.marks is not None:
        question.marks = payload.marks
    if payload.question_text is not None:
        question.question_text = payload.question_text.strip()
    if payload.validation_warnings is not None:
        question.validation_warnings = payload.validation_warnings
    if payload.review_status is not None:
        question.review_status = payload.review_status
    if payload.is_published is not None:
        question.is_published = payload.is_published

    db.commit()
    db.refresh(question)
    return ExtractedQuestionOut.model_validate(question)


@router.get(
    "/api/papers/{paper_id}/questions",
    response_model=list[ExtractedQuestionOut],
)
def list_public_paper_questions(
    paper_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> list[ExtractedQuestionOut]:
    """Return published extracted questions for a published paper (or all for admin)."""
    paper = db.scalar(select(QuestionPaper).where(QuestionPaper.id == paper_id))
    if not paper or (not paper.is_published and not current_admin):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    stmt = (
        select(ExtractedQuestion)
        .where(ExtractedQuestion.question_paper_id == paper_id)
        .order_by(ExtractedQuestion.page_number, ExtractedQuestion.created_at)
    )
    if not current_admin:
        stmt = stmt.where(ExtractedQuestion.is_published.is_(True))

    rows = db.scalars(stmt).all()
    return [ExtractedQuestionOut.model_validate(r) for r in rows]
