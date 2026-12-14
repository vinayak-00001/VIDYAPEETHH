from dataclasses import dataclass
import json
import re
import time
import uuid

import httpx
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings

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
    "algorithm",
    "algorithms",
    "an",
    "and",
    "are",
    "as",
    "at",
    "basic",
    "basics",
    "be",
    "between",
    "briefly",
    "by",
    "can",
    "compare",
    "concept",
    "concepts",
    "define",
    "definition",
    "derive",
    "describe",
    "difference",
    "different",
    "differentiate",
    "discuss",
    "example",
    "examples",
    "explain",
    "following",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "method",
    "methods",
    "neat",
    "note",
    "of",
    "on",
    "or",
    "problem",
    "problems",
    "short",
    "state",
    "step",
    "suitable",
    "system",
    "systems",
    "that",
    "the",
    "their",
    "this",
    "to",
    "types",
    "used",
    "using",
    "versus",
    "what",
    "which",
    "why",
    "with",
    "write",
}


def tokenize_academic_text(text: str) -> set[str]:
    """Extract normalized content tokens (with light plural folding) for topic matching."""
    out: set[str] = set()
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        if len(token) <= 1 or token in _STOP_WORDS:
            continue
        if len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 4 and token.endswith("es") and not token.endswith(("ses", "xes", "zes", "ches", "shes")):
            token = token[:-1]
        elif len(token) > 4 and token.endswith("s") and not token.endswith(("ss", "us", "is", "os")):
            token = token[:-1]
        if token not in _STOP_WORDS:
            out.add(token)
    return out


def compute_topic_relevance(question_text: str, topic_title: str, topic_desc: str | None) -> float:
    """Compute a deterministic overlap score in [0.0, 1.0] resilient to long MAKAUT module descriptions."""
    q_tokens = tokenize_academic_text(question_text)
    if not q_tokens:
        return 0.0

    # Strip "Module X:" prefix so module numbers don't inflate overlap
    clean_title = re.sub(r"^module\s*\d+\s*[:\-–]?\s*", "", topic_title, flags=re.IGNORECASE)
    title_tokens = tokenize_academic_text(clean_title)
    t_tokens = tokenize_academic_text(f"{clean_title} {topic_desc or ''}")
    if not t_tokens:
        return 0.0

    overlap = q_tokens & t_tokens
    if not overlap:
        return 0.0

    # Measure fraction of question terms covered + capped module recall so long syllabi aren't penalized
    q_coverage = len(overlap) / len(q_tokens)
    t_coverage = min(len(overlap) / min(len(t_tokens), 14), 1.0)
    title_coverage = (
        min(len(q_tokens & title_tokens) / min(len(q_tokens), max(len(title_tokens), 1)), 1.0)
        if title_tokens
        else 0.0
    )
    score = 0.60 * q_coverage + 0.25 * t_coverage + 0.15 * title_coverage
    if len(overlap) == 1 and not (q_tokens & title_tokens):
        score = min(score, 0.28)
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


class _SemanticTopicItem(BaseModel):
    index: int = Field(ge=0)
    module_number: int | str | None = None
    confidence: float | None = Field(default=0.0, ge=0.0, le=1.0)


class _SemanticTopicBatch(BaseModel):
    mappings: list[_SemanticTopicItem] = Field(default_factory=list)


def _strip_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    return cleaned


def _semantic_map_with_gemini(
    subject_name: str,
    topics: list[SyllabusTopic],
    candidates: list[tuple[ExtractedQuestion, str | None]],
) -> dict[uuid.UUID, tuple[SyllabusTopic, float]]:
    """Use Gemini free tier (when configured) to semantically map questions lacking strong keyword matches."""
    cfg = get_settings()
    api_key = cfg.gemini_api_key.strip()
    if not api_key or not topics or not candidates:
        return {}

    topic_by_num = {t.module_number: t for t in topics}
    syllabus_lines = "\n".join(
        f"- Module {t.module_number}: {t.title} | {(t.description or '')[:350]}"
        for t in topics
    )
    q_lines = []
    for idx, (q, prev_ctx) in enumerate(candidates):
        ctx_hint = f" [Preceding sub-question: {prev_ctx[:140]}]" if prev_ctx else ""
        q_lines.append(f"{idx}: [{q.question_number}] {q.question_text[:450]}{ctx_hint}")

    prompt = (
        f"You are an academic syllabus classifier for MAKAUT B.Tech subject '{subject_name}'.\n"
        "Map each question below to the SINGLE best matching syllabus module_number based on its computer science / engineering topic.\n"
        "Rules:\n"
        "- Only return a module_number that exists in Syllabus Modules below.\n"
        "- Use preceding sub-question context if a sub-question like (b) references part (a).\n"
        "- Set confidence between 0.0 and 1.0 (0.80+ for clear topic matches, <0.65 if ambiguous, null module_number if unrelated).\n\n"
        f"Syllabus Modules:\n{syllabus_lines}\n\n"
        f"Questions:\n" + "\n".join(q_lines) + "\n\n"
        'Return ONLY valid JSON: {"mappings": [{"index": 0, "module_number": 5, "confidence": 0.9}]}'
    )

    model_name = (cfg.gemini_vision_model or cfg.gemini_model or "gemini-3.5-flash-lite").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }

    for attempt in range(3):
        try:
            with httpx.Client(timeout=max(float(cfg.ai_timeout_seconds), 45.0)) as client:
                resp = client.post(url, headers={"x-goog-api-key": api_key}, json=body)
        except httpx.HTTPError:
            if attempt < 2:
                time.sleep(2.0 * (attempt + 1))
                continue
            return {}

        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(2.0 * (attempt + 1))
            continue
        if resp.status_code != 200:
            return {}

        try:
            raw_txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed_json = json.loads(_strip_fences(raw_txt))
            if isinstance(parsed_json, list):
                parsed_json = {"mappings": parsed_json}
            validated = _SemanticTopicBatch.model_validate(parsed_json)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError):
            return {}

        resolved: dict[uuid.UUID, tuple[SyllabusTopic, float]] = {}
        for item in validated.mappings:
            if not (0 <= item.index < len(candidates)) or item.module_number is None:
                continue
            m_mod = re.search(r"\d+", str(item.module_number))
            if not m_mod:
                continue
            mod_num = int(m_mod.group(0))
            conf_val = float(item.confidence if item.confidence is not None else 0.0)
            if mod_num in topic_by_num:
                q_obj = candidates[item.index][0]
                resolved[q_obj.id] = (topic_by_num[mod_num], round(conf_val, 4))
        return resolved

    return {}


def resolve_subject_for_paper(db: Session, paper: QuestionPaper) -> Subject | None:
    """Resolve official Subject via paper.subject_id, official_code, or offering_code (never by name alone)."""
    if paper.subject_id:
        subject = db.scalar(select(Subject).where(Subject.id == paper.subject_id))
        if subject:
            return subject

    code = paper.subject_code.strip().upper()
    compact_code = re.sub(r"\s+", "", code)
    subject = db.scalar(
        select(Subject).where(func.replace(func.upper(Subject.official_code), " ", "") == compact_code)
    )
    if subject:
        paper.subject_id = subject.id
        return subject

    offering = db.scalar(
        select(SubjectOffering).where(
            func.replace(func.upper(SubjectOffering.offering_code), " ", "") == compact_code
        )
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
            .order_by(ExtractedQuestion.page_number, ExtractedQuestion.id)
        ).all()
    )

    mappings_created = 0
    flagged_for_review = 0
    needs_semantic: list[tuple[ExtractedQuestion, str | None]] = []
    pending_weak: dict[uuid.UUID, list[tuple[SyllabusTopic, float]]] = {}

    for idx, question in enumerate(paper_questions):
        existing_topic_ids = {m.syllabus_topic_id for m in question.topic_mappings}
        has_verified_mapping = any(not m.needs_review for m in question.topic_mappings)
        scored_topics: list[tuple[SyllabusTopic, float]] = []
        for topic in topics:
            score = compute_topic_relevance(
                question.question_text, topic.title, topic.description
            )
            if score >= review_threshold:
                scored_topics.append((topic, score))

        scored_topics.sort(key=lambda pair: pair[1], reverse=True)
        got_high = any(score >= high_confidence_threshold for _, score in scored_topics[:2])
        if not got_high and not has_verified_mapping and topics:
            prev_ctx = None
            if idx > 0 and re.search(r"\([a-zivx]+\)$", question.question_number, re.IGNORECASE):
                prev_ctx = paper_questions[idx - 1].question_text
            needs_semantic.append((question, prev_ctx))

        for topic, score in scored_topics[:2]:
            if topic.id in existing_topic_ids:
                continue
            if score >= high_confidence_threshold:
                mapping = QuestionTopicMapping(
                    extracted_question_id=question.id,
                    syllabus_topic_id=topic.id,
                    match_type="high_confidence_topic_match",
                    confidence_score=score,
                    needs_review=False,
                )
                db.add(mapping)
                existing_topic_ids.add(topic.id)
                mappings_created += 1
            else:
                pending_weak.setdefault(question.id, []).append((topic, score))

    # AI semantic fallback for questions where deterministic keyword scoring fell short
    semantic_hits = (
        _semantic_map_with_gemini(subject.official_name, topics, needs_semantic)
        if needs_semantic
        else {}
    )
    high_ai_qids: set[uuid.UUID] = set()
    for question, _ in needs_semantic:
        hit = semantic_hits.get(question.id)
        if not hit:
            continue
        topic, conf = hit
        if conf < 0.45:
            continue
        is_high = conf >= 0.70
        if is_high:
            high_ai_qids.add(question.id)
        existing_same = next(
            (m for m in question.topic_mappings if m.syllabus_topic_id == topic.id),
            None,
        )
        if existing_same is not None:
            if existing_same.needs_review and is_high:
                existing_same.match_type = "ai_semantic_topic_match"
                existing_same.confidence_score = conf
                existing_same.needs_review = False
            continue
        if is_high:
            for old_m in list(question.topic_mappings):
                if old_m.needs_review:
                    db.delete(old_m)
                    question.topic_mappings.remove(old_m)
        mapping = QuestionTopicMapping(
            extracted_question_id=question.id,
            syllabus_topic_id=topic.id,
            match_type="ai_semantic_topic_match",
            confidence_score=conf,
            needs_review=not is_high,
        )
        db.add(mapping)
        mappings_created += 1
        if not is_high:
            flagged_for_review += 1

    # Persist weak deterministic suggestions only when AI did not provide a high-confidence match
    for question in paper_questions:
        if question.id in high_ai_qids:
            continue
        existing_ids = {m.syllabus_topic_id for m in question.topic_mappings}
        ai_hit = semantic_hits.get(question.id)
        ai_topic_id = ai_hit[0].id if ai_hit and ai_hit[1] >= 0.45 else None
        for topic, score in pending_weak.get(question.id, []):
            if topic.id in existing_ids or topic.id == ai_topic_id:
                continue
            db.add(
                QuestionTopicMapping(
                    extracted_question_id=question.id,
                    syllabus_topic_id=topic.id,
                    match_type="high_confidence_topic_match",
                    confidence_score=score,
                    needs_review=True,
                )
            )
            existing_ids.add(topic.id)
            mappings_created += 1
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
