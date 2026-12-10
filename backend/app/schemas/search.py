import uuid

from pydantic import BaseModel, Field

from app.schemas.academic import SubjectOut


class TopicMappingCreate(BaseModel):
    syllabus_topic_id: uuid.UUID
    match_type: str = Field(
        default="verified_exact",
        pattern="^(verified_exact|high_confidence_topic_match|conceptual_similarity)$",
    )
    confidence_score: float | None = Field(default=1.0, ge=0.0, le=1.0)
    needs_review: bool = False


class TopicMappingReviewUpdate(BaseModel):
    match_type: str | None = Field(
        default=None,
        pattern="^(verified_exact|high_confidence_topic_match|conceptual_similarity)$",
    )
    needs_review: bool | None = None


class TopicMappingOut(BaseModel):
    id: uuid.UUID
    extracted_question_id: uuid.UUID
    syllabus_topic_id: uuid.UUID
    topic_title: str
    module_number: int
    match_type: str
    confidence_score: float | None
    needs_review: bool


class AutoMapResponse(BaseModel):
    paper_id: uuid.UUID
    subject_id: uuid.UUID | None
    mappings_created: int
    flagged_for_review: int
    similarity_links_created: int


class SimilarityLinkConfirmUpdate(BaseModel):
    similarity_type: str | None = Field(
        default=None, pattern="^(identical|conceptually_similar)$"
    )
    is_confirmed: bool


class AppearedPaperRef(BaseModel):
    paper_id: uuid.UUID
    subject_code: str
    branch_code: str
    semester_number: int
    exam_type: str
    exam_year: int


class ExplorerTopicCount(BaseModel):
    topic_id: uuid.UUID
    module_number: int
    title: str
    question_count: int


class ExplorerQuestionOut(BaseModel):
    id: uuid.UUID
    paper_id: uuid.UUID
    page_number: int
    question_number: str
    marks: int
    question_text: str
    source_branch: str
    source_semester: int
    source_exam_type: str
    source_year: int
    verification_status: str
    topic_ids: list[uuid.UUID]
    topic_titles: list[str]
    appeared_count: int
    appeared_papers: list[AppearedPaperRef]


class SubjectExplorerResponse(BaseModel):
    subject: SubjectOut
    mode: str
    modules: list[ExplorerTopicCount]
    questions: list[ExplorerQuestionOut]


class TopicWeightageStat(BaseModel):
    topic_id: uuid.UUID
    module_number: int
    title: str
    question_count: int
    total_marks: int


class SubjectAnalyticsResponse(BaseModel):
    subject_code: str
    subject_name: str
    total_papers: int
    total_questions: int
    marks_distribution: dict[int, int]
    topic_weightage: list[TopicWeightageStat]
