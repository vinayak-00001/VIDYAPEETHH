from datetime import datetime
import uuid

from pydantic import BaseModel, Field


class AnswerSectionSchema(BaseModel):
    heading: str | None = None
    body: str = Field(min_length=1)
    bullets: list[str] = Field(default_factory=list)


class StructuredAnswerPayload(BaseModel):
    structured_for_marks: int = Field(ge=1, le=100)
    summary: str = Field(min_length=1)
    sections: list[AnswerSectionSchema] = Field(min_length=1)
    exam_tips: list[str] = Field(default_factory=list)


class GenerateAnswerRequest(BaseModel):
    marks_target: int | None = Field(default=None, ge=1, le=100)
    language: str = Field(default="en", min_length=2, max_length=16)
    syllabus_version_id: uuid.UUID | None = None
    answer_format: str = Field(
        default="exam_structured",
        pattern="^(exam_structured|concise_revision|step_by_step)$",
    )


class AiAnswerOut(BaseModel):
    id: uuid.UUID
    extracted_question_id: uuid.UUID
    syllabus_version_id: uuid.UUID | None
    marks_target: int
    language: str
    answer_format: str
    answer_payload: StructuredAnswerPayload
    model_provider: str
    model_name: str
    prompt_version: str
    verification_status: str
    cache_hit: bool = False
    created_at: datetime
    updated_at: datetime


class AdminAnswerReviewUpdate(BaseModel):
    answer_payload: StructuredAnswerPayload | None = None
    verification_status: str | None = Field(
        default=None, pattern="^(ai_generated|admin_reviewed|verified)$"
    )
