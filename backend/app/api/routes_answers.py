import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_ai_provider, get_current_admin, get_optional_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    AiGeneratedAnswer,
    ExtractedQuestion,
)
from app.schemas.ai_answer import (
    AdminAnswerReviewUpdate,
    AiAnswerOut,
    GenerateAnswerRequest,
    StructuredAnswerPayload,
)
from app.services.ai_providers import AiAnswerProvider, AiProviderError
from app.services.answer_cache import get_or_generate_cached_answer
from app.services.rate_limiter import ai_generation_limiter, extract_client_key

router = APIRouter(tags=["ai-answers"])
logger = logging.getLogger("vidyapeethh.answers")


def _serialize_answer(row: AiGeneratedAnswer, cache_hit: bool = False) -> AiAnswerOut:
    return AiAnswerOut(
        id=row.id,
        extracted_question_id=row.extracted_question_id,
        syllabus_version_id=row.syllabus_version_id,
        marks_target=row.marks_target,
        language=row.language,
        answer_format=row.answer_format,
        answer_payload=StructuredAnswerPayload.model_validate(row.answer_payload),
        model_provider=row.model_provider,
        model_name=row.model_name,
        prompt_version=row.prompt_version,
        verification_status=row.verification_status,
        cache_hit=cache_hit,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.post("/api/questions/{question_id}/answer", response_model=AiAnswerOut)
def request_question_answer(
    question_id: uuid.UUID,
    request: Request,
    payload: GenerateAnswerRequest | None = None,
    db: Session = Depends(get_db),
    provider: AiAnswerProvider = Depends(get_ai_provider),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> AiAnswerOut:
    """Return a cached AI answer or generate, validate, and cache one on first request."""
    question = db.scalar(
        select(ExtractedQuestion)
        .options(selectinload(ExtractedQuestion.paper))
        .where(ExtractedQuestion.id == question_id)
    )
    if not question or (
        (not question.is_published or not question.paper.is_published)
        and not current_admin
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    req = payload or GenerateAnswerRequest()
    marks_target = req.marks_target or question.marks
    settings = get_settings()
    client_key = extract_client_key(request)

    def _consume_quota_if_uncached() -> None:
        ai_generation_limiter.check_and_consume(
            client_key, settings.ai_rate_limit_per_minute
        )

    try:
        answer_row, cache_hit = get_or_generate_cached_answer(
            db=db,
            question=question,
            provider=provider,
            marks_target=marks_target,
            language=req.language,
            syllabus_version_id=req.syllabus_version_id,
            answer_format=req.answer_format,
            before_generate=_consume_quota_if_uncached,
        )
    except AiProviderError as exc:
        logger.warning(
            "AI answer generation failed for question_id=%s (%s: %s)",
            question.id,
            type(exc).__name__,
            str(exc)[:200],
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI answer service is temporarily unavailable.",
        ) from exc

    return _serialize_answer(answer_row, cache_hit=cache_hit)


@router.get("/api/questions/{question_id}/answers", response_model=list[AiAnswerOut])
def list_cached_answers_for_question(
    question_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> list[AiAnswerOut]:
    """List already cached answer variants for a published question without calling AI."""
    question = db.scalar(
        select(ExtractedQuestion)
        .options(selectinload(ExtractedQuestion.paper))
        .where(ExtractedQuestion.id == question_id)
    )
    if not question or (
        (not question.is_published or not question.paper.is_published)
        and not current_admin
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    rows = db.scalars(
        select(AiGeneratedAnswer)
        .where(AiGeneratedAnswer.extracted_question_id == question_id)
        .order_by(AiGeneratedAnswer.marks_target, AiGeneratedAnswer.created_at)
    ).all()
    return [_serialize_answer(r, cache_hit=True) for r in rows]


@router.get("/api/admin/reviews/answers", response_model=list[AiAnswerOut])
def list_answers_for_review(
    status_filter: str = Query(
        default="ai_generated", pattern="^(ai_generated|admin_reviewed|verified)$"
    ),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> list[AiAnswerOut]:
    """List cached AI answers by verification status for admin review."""
    rows = db.scalars(
        select(AiGeneratedAnswer)
        .where(AiGeneratedAnswer.verification_status == status_filter)
        .order_by(AiGeneratedAnswer.created_at.desc())
    ).all()
    return [_serialize_answer(r, cache_hit=True) for r in rows]


@router.patch("/api/admin/answers/{answer_id}", response_model=AiAnswerOut)
def review_or_verify_answer(
    answer_id: uuid.UUID,
    payload: AdminAnswerReviewUpdate,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
) -> AiAnswerOut:
    """Allow an authorised admin to edit a cached AI answer and mark it reviewed or verified."""
    answer = db.scalar(
        select(AiGeneratedAnswer).where(AiGeneratedAnswer.id == answer_id)
    )
    if not answer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cached answer not found."
        )

    if payload.answer_payload is not None:
        answer.answer_payload = payload.answer_payload.model_dump()
    if payload.verification_status is not None:
        answer.verification_status = payload.verification_status
    answer.reviewed_by_admin_id = current_admin.id

    db.commit()
    db.refresh(answer)
    return _serialize_answer(answer, cache_hit=True)
