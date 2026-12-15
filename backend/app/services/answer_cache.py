from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import threading
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.models.academic import (
    AiGeneratedAnswer,
    ExtractedQuestion,
    QuestionPaper,
    QuestionTopicMapping,
)
from app.services.ai_providers import AiAnswerProvider


@dataclass
class _LockEntry:
    lock: threading.Lock = field(default_factory=threading.Lock)
    waiters: int = 0


_REGISTRY_LOCK = threading.Lock()
_INFLIGHT_KEY_LOCKS: dict[str, _LockEntry] = {}


@contextmanager
def _acquire_key_lock(cache_key: str) -> Iterator[None]:
    """Serialize concurrent generation for identical cache keys and release idle lock entries."""
    with _REGISTRY_LOCK:
        entry = _INFLIGHT_KEY_LOCKS.get(cache_key)
        if entry is None:
            entry = _LockEntry()
            _INFLIGHT_KEY_LOCKS[cache_key] = entry
        entry.waiters += 1
    try:
        with entry.lock:
            yield
    finally:
        with _REGISTRY_LOCK:
            entry.waiters -= 1
            if entry.waiters <= 0 and _INFLIGHT_KEY_LOCKS.get(cache_key) is entry:
                del _INFLIGHT_KEY_LOCKS[cache_key]


def build_cache_key(
    question_id: uuid.UUID,
    syllabus_version_id: uuid.UUID | None,
    marks_target: int,
    language: str,
    answer_format: str,
    prompt_version: str,
) -> str:
    """Build deterministic cache key differentiating marks, language, syllabus, and format."""
    raw = (
        f"{question_id}:"
        f"{syllabus_version_id or 'none'}:"
        f"{marks_target}:"
        f"{language.strip().lower()}:"
        f"{answer_format.strip().lower()}:"
        f"{prompt_version.strip()}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_or_generate_cached_answer(
    db: Session,
    question: ExtractedQuestion,
    provider: AiAnswerProvider,
    marks_target: int,
    language: str = "en",
    syllabus_version_id: uuid.UUID | None = None,
    answer_format: str = "exam_structured",
    before_generate: Callable[[], None] | None = None,
) -> tuple[AiGeneratedAnswer, bool]:
    """Return existing cached answer or generate once under a per-key lock and persist."""
    settings = get_settings()
    prompt_version = settings.ai_prompt_version
    normalized_lang = language.strip().lower()
    normalized_format = answer_format.strip().lower()

    cache_key = build_cache_key(
        question_id=question.id,
        syllabus_version_id=syllabus_version_id,
        marks_target=marks_target,
        language=normalized_lang,
        answer_format=normalized_format,
        prompt_version=prompt_version,
    )

    existing = db.scalar(
        select(AiGeneratedAnswer).where(AiGeneratedAnswer.cache_key == cache_key)
    )
    if existing is not None:
        return existing, True

    with _acquire_key_lock(cache_key):
        # Re-check PostgreSQL after acquiring the lock (handles concurrent requests)
        db.expire_all()
        existing_after_wait = db.scalar(
            select(AiGeneratedAnswer).where(AiGeneratedAnswer.cache_key == cache_key)
        )
        if existing_after_wait is not None:
            return existing_after_wait, True

        # Load paper & mapped syllabus topics for prompt grounding
        full_q = db.scalar(
            select(ExtractedQuestion)
            .options(
                selectinload(ExtractedQuestion.paper),
                selectinload(ExtractedQuestion.topic_mappings).selectinload(
                    QuestionTopicMapping.topic
                ),
            )
            .where(ExtractedQuestion.id == question.id)
        )
        assert full_q is not None
        paper: QuestionPaper = full_q.paper
        topic_titles = [
            m.topic.title for m in full_q.topic_mappings if not m.needs_review
        ]

        if before_generate is not None:
            before_generate()

        generated = provider.generate_answer(
            question_text=full_q.question_text,
            marks_target=marks_target,
            subject_name=paper.subject_name,
            subject_code=paper.subject_code,
            topic_titles=topic_titles,
            language=normalized_lang,
            answer_format=normalized_format,
        )

        record = AiGeneratedAnswer(
            extracted_question_id=full_q.id,
            syllabus_version_id=syllabus_version_id,
            marks_target=marks_target,
            language=normalized_lang,
            answer_format=normalized_format,
            cache_key=cache_key,
            answer_payload=generated.payload.model_dump(),
            model_provider=generated.provider,
            model_name=generated.model_name,
            prompt_version=prompt_version,
            verification_status="ai_generated",
        )
        db.add(record)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raced = db.scalar(
                select(AiGeneratedAnswer).where(AiGeneratedAnswer.cache_key == cache_key)
            )
            if raced is not None:
                return raced, True
            raise

        db.refresh(record)
        return record, False
