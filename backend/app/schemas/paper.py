from datetime import datetime
import uuid

from pydantic import BaseModel, Field


class QuestionPaperOut(BaseModel):
    id: uuid.UUID
    subject_id: uuid.UUID | None
    subject_code: str
    subject_name: str
    branch_code: str
    semester_number: int
    exam_type: str
    exam_year: int
    session: str | None
    time_allotted: str | None
    full_marks: int | None
    original_filename: str
    file_size_bytes: int
    sha256_checksum: str
    page_count: int | None
    extraction_status: str
    is_published: bool
    created_at: datetime


class ExtractedQuestionOut(BaseModel):
    id: uuid.UUID
    question_paper_id: uuid.UUID
    page_number: int
    exam_group: str | None = None
    question_number: str
    marks: int
    question_text: str
    raw_extracted_text: str | None = None
    extraction_method: str | None = None
    validation_warnings: list[str] | None = None
    ocr_confidence: float | None
    review_status: str
    is_published: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExtractionRunResponse(BaseModel):
    paper_id: uuid.UUID
    page_count: int
    ocr_pages: int
    cached_pages: int = 0
    document_classification: str = "digital"
    extracted_count: int
    extraction_status: str
    questions: list[ExtractedQuestionOut]


class ExtractedQuestionUpdate(BaseModel):
    page_number: int | None = Field(default=None, ge=1)
    exam_group: str | None = Field(default=None, max_length=16)
    question_number: str | None = Field(default=None, min_length=1, max_length=32)
    marks: int | None = Field(default=None, ge=1, le=100)
    question_text: str | None = Field(default=None, min_length=3)
    validation_warnings: list[str] | None = None
    review_status: str | None = Field(
        default=None, pattern="^(needs_review|admin_reviewed|verified)$"
    )
    is_published: bool | None = None
