from collections import Counter
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_optional_admin
from app.api.routes_academic import _published_paper_counts, _serialize_subject
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    Branch,
    ExtractedQuestion,
    QuestionPaper,
    QuestionSimilarityLink,
    QuestionTopicMapping,
    Semester,
    Subject,
    SubjectOffering,
    SyllabusTopic,
    SyllabusVersion,
)
from app.schemas.search import (
    AppearedPaperRef,
    ExplorerQuestionOut,
    ExplorerTopicCount,
    SubjectAnalyticsResponse,
    SubjectExplorerResponse,
    TopicWeightageStat,
)
from app.services.analytics import record_analytics_event

router = APIRouter(tags=["search"])


def _find_subject_by_code_or_offering(db: Session, code: str) -> Subject | None:
    normalized = code.strip().upper()
    subject = db.scalar(
        select(Subject)
        .options(
            selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
            selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
        )
        .where(Subject.official_code == normalized)
    )
    if subject:
        return subject

    offering = db.scalar(
        select(SubjectOffering).where(SubjectOffering.offering_code == normalized)
    )
    if offering:
        return db.scalar(
            select(Subject)
            .options(
                selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
                selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
            )
            .where(Subject.id == offering.subject_id)
        )
    return None


def _build_appeared_papers_map(
    db: Session,
    questions: list[ExtractedQuestion],
) -> dict[uuid.UUID, list[AppearedPaperRef]]:
    """Compute deterministic paper-appearance history per question from source + confirmed identical links."""
    if not questions:
        return {}

    q_ids = {q.id for q in questions}
    links = list(
        db.scalars(
            select(QuestionSimilarityLink).where(
                QuestionSimilarityLink.similarity_type == "identical",
                QuestionSimilarityLink.is_confirmed.is_(True),
                (
                    QuestionSimilarityLink.source_question_id.in_(q_ids)
                    | QuestionSimilarityLink.target_question_id.in_(q_ids)
                ),
            )
        ).all()
    )

    related_q_ids = set(q_ids)
    adj: dict[uuid.UUID, set[uuid.UUID]] = {qid: {qid} for qid in q_ids}
    for link in links:
        related_q_ids.add(link.source_question_id)
        related_q_ids.add(link.target_question_id)
        adj.setdefault(link.source_question_id, {link.source_question_id}).add(
            link.target_question_id
        )
        adj.setdefault(link.target_question_id, {link.target_question_id}).add(
            link.source_question_id
        )

    related_questions = list(
        db.scalars(
            select(ExtractedQuestion)
            .options(
                selectinload(ExtractedQuestion.paper).selectinload(QuestionPaper.branch),
                selectinload(ExtractedQuestion.paper).selectinload(QuestionPaper.semester),
            )
            .where(
                ExtractedQuestion.id.in_(related_q_ids),
                ExtractedQuestion.is_published.is_(True),
            )
        ).all()
    )
    q_by_id = {rq.id: rq for rq in related_questions if rq.paper.is_published}

    appeared_map: dict[uuid.UUID, list[AppearedPaperRef]] = {}
    for q in questions:
        papers_by_id: dict[uuid.UUID, AppearedPaperRef] = {}
        for linked_id in adj.get(q.id, {q.id}):
            linked_q = q_by_id.get(linked_id)
            if not linked_q:
                continue
            p = linked_q.paper
            papers_by_id[p.id] = AppearedPaperRef(
                paper_id=p.id,
                subject_code=p.subject_code,
                branch_code=p.branch.code,
                semester_number=p.semester.number,
                exam_type=p.exam_type,
                exam_year=p.exam_year,
            )
        appeared_map[q.id] = sorted(
            papers_by_id.values(), key=lambda ref: ref.exam_year, reverse=True
        )
    return appeared_map


@router.get("/api/subjects/{code}/explorer", response_model=SubjectExplorerResponse)
def get_subject_explorer(
    code: str,
    request: Request,
    mode: str = Query(default="cross", pattern="^(cross|strict)$"),
    branch: str | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=8),
    topic_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> SubjectExplorerResponse:
    """Return subject syllabus modules and published questions in Cross-Branch or Strict mode."""
    subject = _find_subject_by_code_or_offering(db, code)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    if not current_admin:
        record_analytics_event(
            db=db,
            request=request,
            event_type="subject_view",
            entity_type="subject",
            entity_id=subject.official_code,
        )
        if topic_id is not None:
            record_analytics_event(
                db=db,
                request=request,
                event_type="topic_view",
                entity_type="syllabus_topic",
                entity_id=str(topic_id),
            )

    topics = list(
        db.scalars(
            select(SyllabusTopic)
            .join(SyllabusVersion)
            .where(
                SyllabusVersion.subject_id == subject.id,
                SyllabusVersion.is_active.is_(True),
            )
            .order_by(SyllabusTopic.module_number)
        ).all()
    )
    topic_ids_for_subject = {t.id for t in topics}

    # Fetch published questions whose paper belongs to this subject OR mapped to this subject's syllabus
    stmt = (
        select(ExtractedQuestion)
        .join(QuestionPaper)
        .options(
            selectinload(ExtractedQuestion.paper).selectinload(QuestionPaper.branch),
            selectinload(ExtractedQuestion.paper).selectinload(QuestionPaper.semester),
            selectinload(ExtractedQuestion.topic_mappings).selectinload(
                QuestionTopicMapping.topic
            ),
        )
        .where(
            ExtractedQuestion.is_published.is_(True),
            QuestionPaper.is_published.is_(True),
        )
        .distinct()
    )

    if mode == "strict":
        stmt = stmt.where(QuestionPaper.subject_id == subject.id)
        if branch:
            stmt = stmt.join(QuestionPaper.branch).where(
                Branch.code == branch.strip().upper()
            )
        if semester is not None:
            stmt = stmt.join(QuestionPaper.semester).where(
                Semester.number == semester
            )
    else:
        # Topic discovery: include questions from this subject OR mapped to its topics with review cleared
        mapped_q_subq = (
            select(QuestionTopicMapping.extracted_question_id)
            .where(
                QuestionTopicMapping.syllabus_topic_id.in_(topic_ids_for_subject),
                QuestionTopicMapping.needs_review.is_(False),
            )
        )
        stmt = stmt.where(
            (QuestionPaper.subject_id == subject.id)
            | (ExtractedQuestion.id.in_(mapped_q_subq))
        )

    if q:
        stmt = stmt.where(ExtractedQuestion.question_text.ilike(f"%{q.strip()}%"))

    all_matching_questions = list(db.scalars(stmt).all())

    # Compute deterministic counts per syllabus module before filtering by selected topic_id
    topic_counts: Counter[uuid.UUID] = Counter()
    for eq in all_matching_questions:
        for mapping in eq.topic_mappings:
            if mapping.syllabus_topic_id in topic_ids_for_subject and not mapping.needs_review:
                topic_counts[mapping.syllabus_topic_id] += 1

    modules_out = [
        ExplorerTopicCount(
            topic_id=t.id,
            module_number=t.module_number,
            title=t.title,
            question_count=topic_counts.get(t.id, 0),
        )
        for t in topics
    ]

    if topic_id is not None:
        filtered_questions = [
            eq
            for eq in all_matching_questions
            if any(
                m.syllabus_topic_id == topic_id and not m.needs_review
                for m in eq.topic_mappings
            )
        ]
    else:
        filtered_questions = all_matching_questions

    appeared_map = _build_appeared_papers_map(db, filtered_questions)

    questions_out: list[ExplorerQuestionOut] = []
    for eq in filtered_questions:
        valid_mappings = [
            m
            for m in eq.topic_mappings
            if m.syllabus_topic_id in topic_ids_for_subject and not m.needs_review
        ]
        appeared_papers = appeared_map.get(eq.id, [])
        questions_out.append(
            ExplorerQuestionOut(
                id=eq.id,
                paper_id=eq.paper.id,
                page_number=eq.page_number,
                question_number=eq.question_number,
                marks=eq.marks,
                question_text=eq.question_text,
                source_branch=eq.paper.branch.code,
                source_semester=eq.paper.semester.number,
                source_exam_type=eq.paper.exam_type,
                source_year=eq.paper.exam_year,
                verification_status=eq.review_status,
                topic_ids=[m.syllabus_topic_id for m in valid_mappings],
                topic_titles=[m.topic.title for m in valid_mappings],
                appeared_count=len(appeared_papers),
                appeared_papers=appeared_papers,
            )
        )

    counts = _published_paper_counts(db)
    return SubjectExplorerResponse(
        subject=_serialize_subject(subject, counts.get(subject.id, 0)),
        mode=mode,
        modules=modules_out,
        questions=questions_out,
    )


@router.get("/api/subjects/{code}/analytics", response_model=SubjectAnalyticsResponse)
def get_subject_analytics(
    code: str,
    db: Session = Depends(get_db),
) -> SubjectAnalyticsResponse:
    """Calculate deterministic historical counts, marks distribution, and topic weightage."""
    subject = _find_subject_by_code_or_offering(db, code)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    published_papers = list(
        db.scalars(
            select(QuestionPaper).where(
                QuestionPaper.subject_id == subject.id,
                QuestionPaper.is_published.is_(True),
            )
        ).all()
    )

    published_questions = list(
        db.scalars(
            select(ExtractedQuestion)
            .join(QuestionPaper)
            .options(selectinload(ExtractedQuestion.topic_mappings))
            .where(
                QuestionPaper.subject_id == subject.id,
                QuestionPaper.is_published.is_(True),
                ExtractedQuestion.is_published.is_(True),
            )
        ).all()
    )

    marks_dist: Counter[int] = Counter()
    for eq in published_questions:
        marks_dist[eq.marks] += 1

    topics = list(
        db.scalars(
            select(SyllabusTopic)
            .join(SyllabusVersion)
            .where(
                SyllabusVersion.subject_id == subject.id,
                SyllabusVersion.is_active.is_(True),
            )
            .order_by(SyllabusTopic.module_number)
        ).all()
    )

    topic_q_counts: Counter[uuid.UUID] = Counter()
    topic_marks_totals: Counter[uuid.UUID] = Counter()
    for eq in published_questions:
        for m in eq.topic_mappings:
            if not m.needs_review:
                topic_q_counts[m.syllabus_topic_id] += 1
                topic_marks_totals[m.syllabus_topic_id] += eq.marks

    weightage = [
        TopicWeightageStat(
            topic_id=t.id,
            module_number=t.module_number,
            title=t.title,
            question_count=topic_q_counts.get(t.id, 0),
            total_marks=topic_marks_totals.get(t.id, 0),
        )
        for t in topics
    ]

    return SubjectAnalyticsResponse(
        subject_code=subject.official_code,
        subject_name=subject.official_name,
        total_papers=len(published_papers),
        total_questions=len(published_questions),
        marks_distribution=dict(sorted(marks_dist.items())),
        topic_weightage=weightage,
    )


@router.get("/api/questions/search", response_model=list[ExplorerQuestionOut])
def search_published_questions(
    q: str | None = Query(default=None, max_length=200),
    branch: str | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=8),
    subject_code: str | None = Query(default=None),
    exam_type: str | None = Query(default=None),
    exam_year: int | None = Query(default=None, ge=1990, le=2100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ExplorerQuestionOut]:
    """Search published extracted questions with optional strict academic filters."""
    stmt = (
        select(ExtractedQuestion)
        .join(QuestionPaper)
        .options(
            selectinload(ExtractedQuestion.paper).selectinload(QuestionPaper.branch),
            selectinload(ExtractedQuestion.paper).selectinload(QuestionPaper.semester),
            selectinload(ExtractedQuestion.topic_mappings).selectinload(
                QuestionTopicMapping.topic
            ),
        )
        .where(
            ExtractedQuestion.is_published.is_(True),
            QuestionPaper.is_published.is_(True),
        )
        .order_by(
            QuestionPaper.exam_year.desc(),
            ExtractedQuestion.page_number,
            ExtractedQuestion.id,
        )
    )

    if q:
        stmt = stmt.where(ExtractedQuestion.question_text.ilike(f"%{q.strip()}%"))
    if branch:
        stmt = stmt.join(QuestionPaper.branch).where(
            Branch.code == branch.strip().upper()
        )
    if semester is not None:
        stmt = stmt.join(QuestionPaper.semester).where(Semester.number == semester)
    if subject_code:
        stmt = stmt.where(QuestionPaper.subject_code == subject_code.strip().upper())
    if exam_type:
        stmt = stmt.where(QuestionPaper.exam_type == exam_type.strip())
    if exam_year is not None:
        stmt = stmt.where(QuestionPaper.exam_year == exam_year)

    questions = list(db.scalars(stmt.limit(limit).offset(offset)).all())
    appeared_map = _build_appeared_papers_map(db, questions)

    results: list[ExplorerQuestionOut] = []
    for eq in questions:
        valid_mappings = [m for m in eq.topic_mappings if not m.needs_review]
        appeared_papers = appeared_map.get(eq.id, [])
        results.append(
            ExplorerQuestionOut(
                id=eq.id,
                paper_id=eq.paper.id,
                page_number=eq.page_number,
                question_number=eq.question_number,
                marks=eq.marks,
                question_text=eq.question_text,
                source_branch=eq.paper.branch.code,
                source_semester=eq.paper.semester.number,
                source_exam_type=eq.paper.exam_type,
                source_year=eq.paper.exam_year,
                verification_status=eq.review_status,
                topic_ids=[m.syllabus_topic_id for m in valid_mappings],
                topic_titles=[m.topic.title for m in valid_mappings],
                appeared_count=len(appeared_papers),
                appeared_papers=appeared_papers,
            )
        )
    return results
