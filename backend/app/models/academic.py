from datetime import UTC, datetime
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

JSON_VARIANT = JSON().with_variant(JSONB(), "postgresql")

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class AdminUser(Base):
    """Authorised administrator account for Stage 1 Admin Dashboard access."""

    __tablename__ = "admin_users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    token_version: Mapped[int] = mapped_column(
        Integer, default=1, server_default=text("1"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Branch(Base):
    """MAKAUT B.Tech academic branch (e.g., CSE, AIML, IT, ECE, IOT, CS)."""

    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    offerings: Mapped[list["SubjectOffering"]] = relationship(back_populates="branch")


class Semester(Base):
    """Academic semester (1 through 8)."""

    __tablename__ = "semesters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(32), nullable=False)

    offerings: Mapped[list["SubjectOffering"]] = relationship(back_populates="semester")


class Subject(Base):
    """Official subject identity, independent of branch and semester offerings."""

    __tablename__ = "subjects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    official_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    official_name: Mapped[str] = mapped_column(String(255), nullable=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    offerings: Mapped[list["SubjectOffering"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    syllabus_versions: Mapped[list["SyllabusVersion"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )


class SubjectOffering(Base):
    """Links an independent subject to each branch and semester where it is offered."""

    __tablename__ = "subject_offerings"
    __table_args__ = (
        UniqueConstraint("subject_id", "branch_id", "semester_id", name="uq_subject_offering"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False)
    offering_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)

    subject: Mapped["Subject"] = relationship(back_populates="offerings")
    branch: Mapped["Branch"] = relationship(back_populates="offerings")
    semester: Mapped["Semester"] = relationship(back_populates="offerings")


class SyllabusVersion(Base):
    """Official MAKAUT syllabus version for a subject."""

    __tablename__ = "syllabus_versions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    version_label: Mapped[str] = mapped_column(String(64), nullable=False)
    effective_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_pdf_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    subject: Mapped["Subject"] = relationship(back_populates="syllabus_versions")
    topics: Mapped[list["SyllabusTopic"]] = relationship(
        back_populates="syllabus_version", cascade="all, delete-orphan"
    )


class SyllabusTopic(Base):
    """Module/unit topic inside a syllabus version."""

    __tablename__ = "syllabus_topics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    syllabus_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("syllabus_versions.id", ondelete="CASCADE"), nullable=False
    )
    module_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    syllabus_version: Mapped["SyllabusVersion"] = relationship(back_populates="topics")


class QuestionPaper(Base):
    """Uploaded original MAKAUT question paper with preserved academic provenance."""

    __tablename__ = "question_papers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    subject_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    subject_name: Mapped[str] = mapped_column(String(255), nullable=False)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="RESTRICT"), nullable=False)
    exam_type: Mapped[str] = mapped_column(String(64), nullable=False)
    exam_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    session: Mapped[str | None] = mapped_column(String(64), nullable=True)
    time_allotted: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_marks: Mapped[int | None] = mapped_column(Integer, nullable=True)

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    extraction_status: Mapped[str] = mapped_column(String(32), default="uploaded", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    branch: Mapped["Branch"] = relationship()
    semester: Mapped["Semester"] = relationship()
    extracted_questions: Mapped[list["ExtractedQuestion"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )


class ExtractedQuestion(Base):
    """Readable question extracted from an uploaded question paper."""

    __tablename__ = "extracted_questions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    question_paper_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("question_papers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    exam_group: Mapped[str | None] = mapped_column(String(16), nullable=True)
    question_number: Mapped[str] = mapped_column(String(32), nullable=False)
    marks: Mapped[int] = mapped_column(Integer, nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    validation_warnings: Mapped[list[str] | None] = mapped_column(JSON_VARIANT, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_status: Mapped[str] = mapped_column(String(32), default="needs_review", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    paper: Mapped["QuestionPaper"] = relationship(back_populates="extracted_questions")
    topic_mappings: Mapped[list["QuestionTopicMapping"]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )
    ai_answers: Mapped[list["AiGeneratedAnswer"]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )


class QuestionTopicMapping(Base):
    """Maps a single extracted question to one or more syllabus topics without duplication."""

    __tablename__ = "question_topic_mappings"
    __table_args__ = (
        UniqueConstraint("extracted_question_id", "syllabus_topic_id", name="uq_question_topic_map"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    extracted_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extracted_questions.id", ondelete="CASCADE"), nullable=False
    )
    syllabus_topic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False
    )
    match_type: Mapped[str] = mapped_column(
        String(32), default="high_confidence_topic_match", nullable=False
    )
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    question: Mapped["ExtractedQuestion"] = relationship(back_populates="topic_mappings")
    topic: Mapped["SyllabusTopic"] = relationship()


class QuestionSimilarityLink(Base):
    """Distinguishes identical repeated questions from conceptually similar questions."""

    __tablename__ = "question_similarity_links"
    __table_args__ = (
        UniqueConstraint("source_question_id", "target_question_id", name="uq_question_similarity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extracted_questions.id", ondelete="CASCADE"), nullable=False
    )
    target_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extracted_questions.id", ondelete="CASCADE"), nullable=False
    )
    similarity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AiGeneratedAnswer(Base):
    """Centralized persistent AI answer cache keyed by requirement parameters."""

    __tablename__ = "ai_generated_answers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    extracted_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("extracted_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    syllabus_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_versions.id", ondelete="SET NULL"), nullable=True
    )
    marks_target: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    answer_format: Mapped[str] = mapped_column(String(32), default="exam_structured", nullable=False)
    cache_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    answer_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    model_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="ai_generated", nullable=False)
    reviewed_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    question: Mapped["ExtractedQuestion"] = relationship(back_populates="ai_answers")
    variants: Mapped[list["AnswerVariant"]] = relationship(
        back_populates="answer", cascade="all, delete-orphan"
    )


class AnswerVariant(Base):
    """Alternative answer variants for the same question when presentation requirements differ."""

    __tablename__ = "answer_variants"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    answer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_generated_answers.id", ondelete="CASCADE"), nullable=False
    )
    variant_label: Mapped[str] = mapped_column(String(64), nullable=False)
    marks_target: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    answer_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    answer: Mapped["AiGeneratedAnswer"] = relationship(back_populates="variants")


class DocumentPageExtraction(Base):
    """Cached per-page classification and extraction result keyed by source document SHA-256."""

    __tablename__ = "document_page_extractions"
    __table_args__ = (
        UniqueConstraint("sha256_checksum", "page_number", name="uq_doc_page_cache"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    page_classification: Mapped[str] = mapped_column(String(16), nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_json: Mapped[dict | None] = mapped_column(JSON_VARIANT, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AnalyticsEvent(Base):
    """Privacy-conscious usage tracking for Stage 1 private Admin Dashboard analytics."""

    __tablename__ = "analytics_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    visitor_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
