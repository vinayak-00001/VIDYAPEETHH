from collections import Counter
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased, joinedload

from app.api.deps import get_optional_admin
from app.api.routes_academic import _load_subject_with_count, _serialize_subject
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
    SyllabusTopic,
)
from app.schemas.search import (
    AppearedPaperRef,
    ExplorerQuestionOut,
    ExplorerTopicCount,
    SubjectAnalyticsResponse,
    SubjectExplorerResponse,
    TopicWeightageStat,
)
from app.services.analytics import schedule_analytics_events

router = APIRouter(tags=["search"])


def _active_topics_for_subject(subject: Subject) -> list[SyllabusTopic]:
    return sorted(
        [t for sv in subject.syllabus_versions if sv.is_active for t in sv.topics],
        key=lambda t: (t.module_number, str(t.id)),
    )


def _build_appeared_papers_map(
    db: Session,
    questions: list[ExtractedQuestion],
) -> dict[uuid.UUID, list[AppearedPaperRef]]:
    """Compute deterministic paper-appearance history per question in a single SQL JOIN."""
    if not questions:
        return {}

    q_ids = {q.id for q in questions}
    papers_by_q_id: dict[uuid.UUID, AppearedPaperRef] = {}
    for q in questions:
        if q.is_published and q.paper.is_published:
            p = q.paper
            papers_by_q_id[q.id] = AppearedPaperRef(
                paper_id=p.id,
                subject_code=p.subject_code,
                branch_code=p.branch.code,
                semester_number=p.semester.number,
                exam_type=p.exam_type,
                exam_year=p.exam_year,
            )

    SrcQ = aliased(ExtractedQuestion)
    SrcP = aliased(QuestionPaper)
    SrcB = aliased(Branch)
    SrcS = aliased(Semester)
    TgtQ = aliased(ExtractedQuestion)
    TgtP = aliased(QuestionPaper)
    TgtB = aliased(Branch)
    TgtS = aliased(Semester)

    link_rows = db.execute(
        select(
            SrcQ.id,
            SrcQ.is_published,
            SrcP.id,
            SrcP.is_published,
            SrcP.subject_code,
            SrcB.code,
            SrcS.number,
            SrcP.exam_type,
            SrcP.exam_year,
            TgtQ.id,
            TgtQ.is_published,
            TgtP.id,
            TgtP.is_published,
            TgtP.subject_code,
            TgtB.code,
            TgtS.number,
            TgtP.exam_type,
            TgtP.exam_year,
        )
        .select_from(QuestionSimilarityLink)
        .join(SrcQ, QuestionSimilarityLink.source_question_id == SrcQ.id)
        .join(SrcP, SrcQ.question_paper_id == SrcP.id)
        .join(SrcB, SrcP.branch_id == SrcB.id)
        .join(SrcS, SrcP.semester_id == SrcS.id)
        .join(TgtQ, QuestionSimilarityLink.target_question_id == TgtQ.id)
        .join(TgtP, TgtQ.question_paper_id == TgtP.id)
        .join(TgtB, TgtP.branch_id == TgtB.id)
        .join(TgtS, TgtP.semester_id == TgtS.id)
        .where(
            QuestionSimilarityLink.similarity_type == "identical",
            QuestionSimilarityLink.is_confirmed.is_(True),
            (
                QuestionSimilarityLink.source_question_id.in_(q_ids)
                | QuestionSimilarityLink.target_question_id.in_(q_ids)
            ),
        )
    ).all()

    adj: dict[uuid.UUID, set[uuid.UUID]] = {qid: {qid} for qid in q_ids}
    for row in link_rows:
        (
            src_q_id,
            src_q_pub,
            src_p_id,
            src_p_pub,
            src_subj,
            src_branch,
            src_sem,
            src_type,
            src_year,
            tgt_q_id,
            tgt_q_pub,
            tgt_p_id,
            tgt_p_pub,
            tgt_subj,
            tgt_branch,
            tgt_sem,
            tgt_type,
            tgt_year,
        ) = row
        adj.setdefault(src_q_id, {src_q_id}).add(tgt_q_id)
        adj.setdefault(tgt_q_id, {tgt_q_id}).add(src_q_id)
        if src_q_pub and src_p_pub and src_q_id not in papers_by_q_id:
            papers_by_q_id[src_q_id] = AppearedPaperRef(
                paper_id=src_p_id,
                subject_code=src_subj,
                branch_code=src_branch,
                semester_number=src_sem,
                exam_type=src_type,
                exam_year=src_year,
            )
        if tgt_q_pub and tgt_p_pub and tgt_q_id not in papers_by_q_id:
            papers_by_q_id[tgt_q_id] = AppearedPaperRef(
                paper_id=tgt_p_id,
                subject_code=tgt_subj,
                branch_code=tgt_branch,
                semester_number=tgt_sem,
                exam_type=tgt_type,
                exam_year=tgt_year,
            )

    appeared_map: dict[uuid.UUID, list[AppearedPaperRef]] = {}
    for q in questions:
        papers_by_id: dict[uuid.UUID, AppearedPaperRef] = {}
        for linked_id in adj.get(q.id, {q.id}):
            ref = papers_by_q_id.get(linked_id)
            if ref is not None:
                papers_by_id[ref.paper_id] = ref
        appeared_map[q.id] = sorted(
            papers_by_id.values(), key=lambda ref: ref.exam_year, reverse=True
        )
    return appeared_map


@router.get("/api/subjects/{code}/explorer", response_model=SubjectExplorerResponse)
def get_subject_explorer(
    code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    mode: str = Query(default="cross", pattern="^(cross|strict)$"),
    branch: str | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=8),
    topic_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_admin: AdminUser | None = Depends(get_optional_admin),
) -> SubjectExplorerResponse:
    """Return subject syllabus modules and published questions in Cross-Branch or Strict mode."""
    loaded = _load_subject_with_count(db, code, include_active_syllabus=True)
    if not loaded:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
    subject, published_paper_count = loaded

    if not current_admin:
        events: list[tuple[str, str | None, str | None]] = [
            ("subject_view", "subject", subject.official_code)
        ]
        if topic_id is not None:
            events.append(("topic_view", "syllabus_topic", str(topic_id)))
        schedule_analytics_events(background_tasks, db, request, events)

    topics = _active_topics_for_subject(subject)
    topic_ids_for_subject = {t.id for t in topics}

    # Fetch published questions whose paper belongs to this subject OR mapped to this subject's syllabus
    stmt = (
        select(ExtractedQuestion)
        .join(QuestionPaper)
        .options(
            joinedload(ExtractedQuestion.paper).joinedload(QuestionPaper.branch),
            joinedload(ExtractedQuestion.paper).joinedload(QuestionPaper.semester),
            joinedload(ExtractedQuestion.topic_mappings).joinedload(
                QuestionTopicMapping.topic
            ),
        )
        .where(
            ExtractedQuestion.is_published.is_(True),
            QuestionPaper.is_published.is_(True),
        )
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
    elif topic_ids_for_subject:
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
    else:
        stmt = stmt.where(QuestionPaper.subject_id == subject.id)

    if q:
        stmt = stmt.where(ExtractedQuestion.question_text.ilike(f"%{q.strip()}%"))

    all_matching_questions = list(db.scalars(stmt).unique().all())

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

    return SubjectExplorerResponse(
        subject=_serialize_subject(subject, published_paper_count),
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
    loaded = _load_subject_with_count(db, code, include_active_syllabus=True)
    if not loaded:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
    subject, published_paper_count = loaded

    published_questions = list(
        db.scalars(
            select(ExtractedQuestion)
            .join(QuestionPaper)
            .options(joinedload(ExtractedQuestion.topic_mappings))
            .where(
                QuestionPaper.subject_id == subject.id,
                QuestionPaper.is_published.is_(True),
                ExtractedQuestion.is_published.is_(True),
            )
        )
        .unique()
        .all()
    )

    marks_dist: Counter[int] = Counter()
    for eq in published_questions:
        marks_dist[eq.marks] += 1

    topics = _active_topics_for_subject(subject)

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
        total_papers=published_paper_count,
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
    id_stmt = (
        select(ExtractedQuestion.id)
        .join(QuestionPaper)
        .where(
            ExtractedQuestion.is_published.is_(True),
            QuestionPaper.is_published.is_(True),
        )
    )

    if q:
        id_stmt = id_stmt.where(ExtractedQuestion.question_text.ilike(f"%{q.strip()}%"))
    if branch:
        id_stmt = id_stmt.join(QuestionPaper.branch).where(
            Branch.code == branch.strip().upper()
        )
    if semester is not None:
        id_stmt = id_stmt.join(QuestionPaper.semester).where(Semester.number == semester)
    if subject_code:
        id_stmt = id_stmt.where(QuestionPaper.subject_code == subject_code.strip().upper())
    if exam_type:
        id_stmt = id_stmt.where(QuestionPaper.exam_type == exam_type.strip())
    if exam_year is not None:
        id_stmt = id_stmt.where(QuestionPaper.exam_year == exam_year)

    page_ids_subq = (
        id_stmt.order_by(
            QuestionPaper.exam_year.desc(),
            ExtractedQuestion.page_number,
            ExtractedQuestion.id,
        )
        .limit(limit)
        .offset(offset)
        .subquery()
    )

    questions = list(
        db.scalars(
            select(ExtractedQuestion)
            .join(QuestionPaper)
            .options(
                joinedload(ExtractedQuestion.paper).joinedload(QuestionPaper.branch),
                joinedload(ExtractedQuestion.paper).joinedload(QuestionPaper.semester),
                joinedload(ExtractedQuestion.topic_mappings).joinedload(
                    QuestionTopicMapping.topic
                ),
            )
            .where(ExtractedQuestion.id.in_(select(page_ids_subq.c.id)))
            .order_by(
                QuestionPaper.exam_year.desc(),
                ExtractedQuestion.page_number,
                ExtractedQuestion.id,
            )
        )
        .unique()
        .all()
    )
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
