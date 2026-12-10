from dataclasses import dataclass
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.academic import (
    ExtractedQuestion,
    QuestionPaper,
    QuestionSimilarityLink,
    QuestionTopicMapping,
    Subject,
    SubjectOffering,
    SyllabusTopic,
    SyllabusVersion,
)

_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "between",
    "by",
    "can",
    "compare",
    "define",
    "derive",
    "describe",
    "differentiate",
    "discuss",
    "explain",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "neat",
    "note",
    "of",
    "on",
    "or",
    "short",
    "state",
    "step",
    "that",
    "the",
    "their",
    "this",
    "to",
    "used",
    "versus",
    "what",
    "which",
    "why",
    "with",
    "write",
}


def tokenize_academic_text(text: str) -> set[str]:
    """Extract normalized content tokens for deterministic topic and similarity matching."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOP_WORDS}


def compute_topic_relevance(question_text: str, topic_title: str, topic_desc: str | None) -> float:
    """Compute a deterministic overlap score in [0.0, 1.0] between a question and a syllabus topic."""
    q_tokens = tokenize_academic_text(question_text)
    if not q_tokens:
        return 0.0

    # Strip "Module X:" prefix so module numbers don't inflate overlap
    clean_title = re.sub(r"^module\s*\d+\s*[:\-–]?\s*", "", topic_title, flags=re.IGNORECASE)
    topic_text = f"{clean_title} {topic_desc or ''}"
    t_tokens = tokenize_academic_text(topic_text)
    if not t_tokens:
        return 0.0

    overlap = q_tokens & t_tokens
    if not overlap:
        return 0.0

    # Favor coverage of topic keywords plus overall Jaccard balance
    topic_coverage = len(overlap) / len(t_tokens)
    jaccard = len(overlap) / len(q_tokens | t_tokens)
    score = 0.7 * topic_coverage + 0.3 * jaccard
    return round(min(score, 1.0), 4)


def compute_question_jaccard(text_a: str, text_b: str) -> float:
    """Compute Jaccard token similarity between two extracted questions."""
    tokens_a = tokenize_academic_text(text_a)
    tokens_b = tokenize_academic_text(text_b)
    if not tokens_a or not tokens_b:
        return 0.0
    return round(len(tokens_a & tokens_b) / len(tokens_a | tokens_b), 4)


@dataclass(frozen=True)
class AutoMapSummary:
    paper_id: uuid.UUID
    subject_id: uuid.UUID | None
    mappings_created: int
    flagged_for_review: int
    similarity_links_created: int


def resolve_subject_for_paper(db: Session, paper: QuestionPaper) -> Subject | None:
    """Resolve official Subject via paper.subject_id, official_code, or offering_code (never by name alone)."""
    if paper.subject_id:
        subject = db.scalar(select(Subject).where(Subject.id == paper.subject_id))
        if subject:
            return subject

    code = paper.subject_code.strip().upper()
    subject = db.scalar(select(Subject).where(Subject.official_code == code))
    if subject:
        paper.subject_id = subject.id
        return subject

    offering = db.scalar(
        select(SubjectOffering).where(SubjectOffering.offering_code == code)
    )
    if offering:
        subject = db.scalar(select(Subject).where(Subject.id == offering.subject_id))
        if subject:
            paper.subject_id = subject.id
            return subject

    return None


def auto_map_paper_questions(
    db: Session,
    paper: QuestionPaper,
    high_confidence_threshold: float = 0.35,
    review_threshold: float = 0.15,
) -> AutoMapSummary:
    """Map extracted questions to active syllabus topics and detect repeated/similar questions."""
    subject = resolve_subject_for_paper(db, paper)
    if not subject:
        return AutoMapSummary(
            paper_id=paper.id,
            subject_id=None,
            mappings_created=0,
            flagged_for_review=0,
            similarity_links_created=0,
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

    paper_questions = list(
        db.scalars(
            select(ExtractedQuestion)
            .options(selectinload(ExtractedQuestion.topic_mappings))
            .where(ExtractedQuestion.question_paper_id == paper.id)
        ).all()
    )

    mappings_created = 0
    flagged_for_review = 0

    for question in paper_questions:
        existing_topic_ids = {m.syllabus_topic_id for m in question.topic_mappings}
        scored_topics: list[tuple[SyllabusTopic, float]] = []
        for topic in topics:
            score = compute_topic_relevance(
                question.question_text, topic.title, topic.description
            )
            if score >= review_threshold:
                scored_topics.append((topic, score))

        scored_topics.sort(key=lambda pair: pair[1], reverse=True)
        for topic, score in scored_topics[:2]:
            if topic.id in existing_topic_ids:
                continue
            is_high = score >= high_confidence_threshold
            mapping = QuestionTopicMapping(
                extracted_question_id=question.id,
                syllabus_topic_id=topic.id,
                match_type="high_confidence_topic_match",
                confidence_score=score,
                needs_review=not is_high,
            )
            db.add(mapping)
            mappings_created += 1
            if not is_high:
                flagged_for_review += 1

    # Detect identical vs conceptually similar questions across other papers of the same subject
    other_questions = list(
        db.scalars(
            select(ExtractedQuestion)
            .join(QuestionPaper)
            .where(
                QuestionPaper.subject_id == subject.id,
                ExtractedQuestion.question_paper_id != paper.id,
            )
        ).all()
    )

    similarity_links_created = 0
    for q in paper_questions:
        for other in other_questions:
            jaccard = compute_question_jaccard(q.question_text, other.question_text)
            if jaccard < 0.50:
                continue

            sim_type = "identical" if jaccard >= 0.80 else "conceptually_similar"
            exists = db.scalar(
                select(QuestionSimilarityLink).where(
                    (
                        (QuestionSimilarityLink.source_question_id == q.id)
                        & (QuestionSimilarityLink.target_question_id == other.id)
                    )
                    | (
                        (QuestionSimilarityLink.source_question_id == other.id)
                        & (QuestionSimilarityLink.target_question_id == q.id)
                    )
                )
            )
            if exists:
                continue

            db.add(
                QuestionSimilarityLink(
                    source_question_id=q.id,
                    target_question_id=other.id,
                    similarity_type=sim_type,
                    confidence_score=jaccard,
                    is_confirmed=False,
                )
            )
            similarity_links_created += 1

    db.commit()
    return AutoMapSummary(
        paper_id=paper.id,
        subject_id=subject.id,
        mappings_created=mappings_created,
        flagged_for_review=flagged_for_review,
        similarity_links_created=similarity_links_created,
    )
