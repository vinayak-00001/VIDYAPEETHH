import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_optional_admin, get_storage
from app.core.database import get_db
from app.models.academic import AdminUser, ExtractedQuestion, QuestionPaper
from app.schemas.paper import (
    ExtractedQuestionOut,
    ExtractedQuestionUpdate,
    ExtractionRunResponse,
)
from app.services.pdf_extractor import OcrUnavailableError, extract_pdf_pages
from app.services.question_parser import parse_questions_from_pages
from app.services.storage import StorageBackend

router = APIRouter(tags=["questions"])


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
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    _: AdminUser = Depends(get_current_admin),
) -> ExtractionRunResponse:
    """Run PyMuPDF text extraction (with OpenCV + Tesseract OCR fallback) and normalize questions."""
    paper = db.scalar(select(QuestionPaper).where(QuestionPaper.id == paper_id))
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    try:
        pdf_path = storage.get_file_path(paper.storage_key)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF file is missing.",
        ) from exc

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

    try:
        extraction = extract_pdf_pages(pdf_path)
    except OcrUnavailableError as exc:
        paper.extraction_status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        paper.extraction_status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to extract PDF: {exc}",
        ) from exc

    parsed = parse_questions_from_pages(extraction.pages)

    created_rows: list[ExtractedQuestion] = []
    for item in parsed:
        row = ExtractedQuestion(
            question_paper_id=paper.id,
            page_number=item.page_number,
            question_number=item.question_number,
            marks=item.marks,
            question_text=item.question_text,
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
    if payload.question_number is not None:
        question.question_number = payload.question_number.strip()
    if payload.marks is not None:
        question.marks = payload.marks
    if payload.question_text is not None:
        question.question_text = payload.question_text.strip()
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
