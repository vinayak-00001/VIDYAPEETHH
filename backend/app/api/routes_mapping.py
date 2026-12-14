import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    ExtractedQuestion,
    QuestionPaper,
    QuestionSimilarityLink,
    QuestionTopicMapping,
    SyllabusTopic,
)
from app.schemas.search import (
    AutoMapResponse,
    SimilarityLinkConfirmUpdate,
    TopicMappingCreate,
    TopicMappingOut,
    TopicMappingReviewUpdate,
)
from app.services.syllabus_mapper import auto_map_paper_questions

router = APIRouter(prefix="/api/admin", tags=["admin-mapping"])


def _serialize_mapping(mapping: QuestionTopicMapping) -> TopicMappingOut:
    return TopicMappingOut(
        id=mapping.id,
        extracted_question_id=mapping.extracted_question_id,
        syllabus_topic_id=mapping.syllabus_topic_id,
        topic_title=mapping.topic.title,
        module_number=mapping.topic.module_number,
        match_type=mapping.match_type,
        confidence_score=mapping.confidence_score,
        needs_review=mapping.needs_review,
    )


@router.post("/papers/{paper_id}/auto-map", response_model=AutoMapResponse)
def auto_map_paper(
    paper_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> AutoMapResponse:
    """Automatically map extracted questions to active syllabus topics and detect similar questions."""
    paper = db.scalar(select(QuestionPaper).where(QuestionPaper.id == paper_id))
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found.")

    summary = auto_map_paper_questions(db, paper)
    return AutoMapResponse(
        paper_id=summary.paper_id,
        subject_id=summary.subject_id,
        mappings_created=summary.mappings_created,
        flagged_for_review=summary.flagged_for_review,
        similarity_links_created=summary.similarity_links_created,
    )


@router.post(
    "/questions/{question_id}/mappings",
    response_model=TopicMappingOut,
    status_code=status.HTTP_201_CREATED,
)
def add_question_topic_mapping(
    question_id: uuid.UUID,
    payload: TopicMappingCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> TopicMappingOut:
    """Manually map an extracted question to a syllabus topic."""
    question = db.scalar(
        select(ExtractedQuestion).where(ExtractedQuestion.id == question_id)
    )
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    topic = db.scalar(
        select(SyllabusTopic).where(SyllabusTopic.id == payload.syllabus_topic_id)
    )
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Syllabus topic not found.")

    existing = db.scalar(
        select(QuestionTopicMapping).where(
            QuestionTopicMapping.extracted_question_id == question_id,
            QuestionTopicMapping.syllabus_topic_id == payload.syllabus_topic_id,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Question is already mapped to this syllabus topic.",
        )

    mapping = QuestionTopicMapping(
        extracted_question_id=question_id,
        syllabus_topic_id=payload.syllabus_topic_id,
        match_type=payload.match_type,
        confidence_score=payload.confidence_score,
        needs_review=payload.needs_review,
    )
    db.add(mapping)
    db.commit()

    created = db.scalar(
        select(QuestionTopicMapping)
        .options(selectinload(QuestionTopicMapping.topic))
        .where(QuestionTopicMapping.id == mapping.id)
    )
    assert created is not None
    return _serialize_mapping(created)


@router.get("/reviews/mappings", response_model=list[TopicMappingOut])
def list_mappings_needing_review(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> list[TopicMappingOut]:
    """List uncertain question-to-syllabus mappings flagged for admin review."""
    rows = db.scalars(
        select(QuestionTopicMapping)
        .options(selectinload(QuestionTopicMapping.topic))
        .where(QuestionTopicMapping.needs_review.is_(True))
    ).all()
    return [_serialize_mapping(r) for r in rows]


@router.patch("/mappings/{mapping_id}", response_model=TopicMappingOut)
def review_topic_mapping(
    mapping_id: uuid.UUID,
    payload: TopicMappingReviewUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> TopicMappingOut:
    """Approve or update a question-to-syllabus topic mapping."""
    mapping = db.scalar(
        select(QuestionTopicMapping)
        .options(selectinload(QuestionTopicMapping.topic))
        .where(QuestionTopicMapping.id == mapping_id)
    )
    if not mapping:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mapping not found.")

    if payload.match_type is not None:
        mapping.match_type = payload.match_type
    if payload.needs_review is not None:
        mapping.needs_review = payload.needs_review

    db.commit()
    db.refresh(mapping)
    return _serialize_mapping(mapping)


@router.delete("/mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic_mapping(
    mapping_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> None:
    mapping = db.scalar(
        select(QuestionTopicMapping).where(QuestionTopicMapping.id == mapping_id)
    )
    if not mapping:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mapping not found.")
    db.delete(mapping)
    db.commit()


@router.get("/reviews/similarity")
def list_unconfirmed_similarity_links(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> list[dict]:
    """List unconfirmed question similarity links for admin review."""
    links = db.scalars(
        select(QuestionSimilarityLink).where(
            QuestionSimilarityLink.is_confirmed.is_(False)
        )
    ).all()
    if not links:
        return []

    q_ids = {l.source_question_id for l in links} | {l.target_question_id for l in links}
    questions = db.scalars(
        select(ExtractedQuestion).where(ExtractedQuestion.id.in_(q_ids))
    ).all()
    q_map = {q.id: q for q in questions}

    return [
        {
            "id": str(link.id),
            "similarity_type": link.similarity_type,
            "confidence_score": link.confidence_score,
            "is_confirmed": link.is_confirmed,
            "source_question": (
                q_map[link.source_question_id].question_text
                if link.source_question_id in q_map
                else ""
            ),
            "target_question": (
                q_map[link.target_question_id].question_text
                if link.target_question_id in q_map
                else ""
            ),
        }
        for link in links
    ]


@router.patch("/similarity/{link_id}")
def confirm_similarity_link(
    link_id: uuid.UUID,
    payload: SimilarityLinkConfirmUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    """Confirm or adjust whether two questions are identical vs conceptually similar."""
    link = db.scalar(
        select(QuestionSimilarityLink).where(QuestionSimilarityLink.id == link_id)
    )
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Similarity link not found.")

    if payload.similarity_type is not None:
        link.similarity_type = payload.similarity_type
    link.is_confirmed = payload.is_confirmed
    db.commit()
    return {
        "id": str(link.id),
        "similarity_type": link.similarity_type,
        "is_confirmed": link.is_confirmed,
    }
