from sqlalchemy import event, select
from fastapi.testclient import TestClient
import pymupdf

from app.core.config import Settings
from app.core.database import build_engine
from app.models.academic import (
    AnalyticsEvent,
    ExtractedQuestion,
    QuestionSimilarityLink,
    QuestionTopicMapping,
)
from tests.conftest import TestingSessionLocal, test_engine


def _seed_subject_with_similarity_and_multi_topics(
    client: TestClient,
    admin_headers: dict[str, str],
) -> tuple[str, str, str]:
    """Create two branches/papers for the same subject with syllabus topics, mappings, and similarity."""
    subj_resp = client.post(
        "/api/admin/subjects",
        headers=admin_headers,
        json={
            "official_code": "PCC-CS502",
            "official_name": "Operating Systems",
            "offerings": [
                {"branch_code": "CSE", "semester_number": 5, "offering_code": "PCC-CS502"},
                {"branch_code": "IT", "semester_number": 5, "offering_code": "PCC-IT502"},
            ],
        },
    )
    assert subj_resp.status_code == 201

    syl_resp = client.post(
        "/api/admin/subjects/PCC-CS502/syllabi",
        headers=admin_headers,
        json={
            "version_label": "MAKAUT R23",
            "effective_year": 2023,
            "is_active": True,
            "topics": [
                {
                    "module_number": 1,
                    "title": "Module 1: Process Management",
                    "description": "CPU scheduling algorithms and deadlocks.",
                },
                {
                    "module_number": 2,
                    "title": "Module 2: Memory Management",
                    "description": "Paging, segmentation, and virtual memory.",
                },
            ],
        },
    )
    assert syl_resp.status_code == 201
    topics = syl_resp.json()["topics"]
    t1_id = topics[0]["id"]
    t2_id = topics[1]["id"]

    # Create 2 papers (CSE 2023 and IT 2024)
    def _upload_and_publish(branch: str, year: str, q_text: str) -> tuple[str, list[str]]:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 60), f"Group - B\n{q_text}", fontsize=10)
        up = client.post(
            "/api/admin/papers/upload",
            headers=admin_headers,
            files={"file": (f"os_{branch}_{year}.pdf", doc.tobytes(), "application/pdf")},
            data={
                "branch_code": branch,
                "semester_number": "5",
                "subject_code": "PCC-CS502",
                "subject_name": "Operating Systems",
                "exam_type": "End Sem",
                "exam_year": year,
            },
        )
        assert up.status_code == 201
        pid = up.json()["id"]
        ext = client.post(f"/api/admin/papers/{pid}/extract", headers=admin_headers)
        assert ext.status_code == 200
        qids = [q["id"] for q in ext.json()["questions"]]
        assert (
            client.patch(
                f"/api/admin/papers/{pid}/publish?is_published=true",
                headers=admin_headers,
            ).status_code
            == 200
        )
        for qid in qids:
            assert (
                client.patch(
                    f"/api/admin/questions/{qid}",
                    headers=admin_headers,
                    json={"review_status": "verified", "is_published": True},
                ).status_code
                == 200
            )
        return pid, qids

    p1_id, p1_qids = _upload_and_publish(
        "CSE",
        "2023",
        "2. (a) Explain deadlock prevention and virtual memory paging. [5]\n"
        "2. (b) Describe round robin CPU scheduling. [5]",
    )
    p2_id, p2_qids = _upload_and_publish(
        "IT",
        "2024",
        "3. (a) Explain deadlock prevention and virtual memory paging. [5]",
    )

    with TestingSessionLocal() as db:
        import uuid

        q1 = db.scalar(select(ExtractedQuestion).where(ExtractedQuestion.id == uuid.UUID(p1_qids[0])))
        q2 = db.scalar(select(ExtractedQuestion).where(ExtractedQuestion.id == uuid.UUID(p1_qids[1])))
        q3 = db.scalar(select(ExtractedQuestion).where(ExtractedQuestion.id == uuid.UUID(p2_qids[0])))
        assert q1 and q2 and q3
        # Map q1 to BOTH topics to exercise collection joinedload + search pagination
        db.add_all(
            [
                QuestionTopicMapping(
                    extracted_question_id=q1.id,
                    syllabus_topic_id=uuid.UUID(t1_id),
                    match_type="high_confidence_topic_match",
                    confidence_score=1.0,
                    needs_review=False,
                ),
                QuestionTopicMapping(
                    extracted_question_id=q1.id,
                    syllabus_topic_id=uuid.UUID(t2_id),
                    match_type="high_confidence_topic_match",
                    confidence_score=0.9,
                    needs_review=False,
                ),
                QuestionTopicMapping(
                    extracted_question_id=q2.id,
                    syllabus_topic_id=uuid.UUID(t1_id),
                    match_type="high_confidence_topic_match",
                    confidence_score=1.0,
                    needs_review=False,
                ),
                QuestionSimilarityLink(
                    source_question_id=q1.id,
                    target_question_id=q3.id,
                    confidence_score=1.0,
                    similarity_type="identical",
                    is_confirmed=True,
                ),
            ]
        )
        db.commit()

    return p1_id, p2_id, p1_qids[0]


def test_engine_enables_pre_ping_and_sets_pool_recycle() -> None:
    cfg = Settings(_env_file=None)
    eng = build_engine(cfg)
    try:
        assert eng.pool._pre_ping is True
        assert eng.pool._recycle == 180
    finally:
        eng.dispose()


def test_hot_public_endpoints_respect_sql_query_budgets(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    p1_id, p2_id, q1_id = _seed_subject_with_similarity_and_multi_topics(client, admin_headers)
    client.cookies.clear()

    executed_ops: list[str] = []

    def _capture(conn, cursor, statement, parameters, context, executemany):
        executed_ops.append(statement.strip().split()[0].upper())

    event.listen(test_engine, "before_cursor_execute", _capture)
    try:
        executed_ops.clear()
        subj_list = client.get("/api/subjects")
        assert subj_list.status_code == 200
        assert len(subj_list.json()) == 1
        assert subj_list.json()[0]["stored_papers_count"] == 2
        assert executed_ops == ["SELECT"]

        executed_ops.clear()
        subj_one = client.get("/api/subjects/PCC-CS502")
        assert subj_one.status_code == 200
        assert subj_one.json()["stored_papers_count"] == 2
        assert executed_ops == ["SELECT"]

        executed_ops.clear()
        papers_list = client.get("/api/papers")
        assert papers_list.status_code == 200
        assert len(papers_list.json()) == 2
        assert executed_ops == ["SELECT"]

        executed_ops.clear()
        paper_one = client.get(f"/api/papers/{p1_id}")
        assert paper_one.status_code == 200
        assert executed_ops.count("SELECT") == 1

        executed_ops.clear()
        explorer = client.get("/api/subjects/PCC-CS502/explorer?mode=cross")
        assert explorer.status_code == 200
        exp_data = explorer.json()
        assert len(exp_data["modules"]) == 2
        assert len(exp_data["questions"]) == 3
        q1_row = next(q for q in exp_data["questions"] if q["id"] == q1_id)
        assert sorted(q1_row["topic_titles"]) == [
            "Module 1: Process Management",
            "Module 2: Memory Management",
        ]
        assert q1_row["appeared_count"] == 2
        assert {p["paper_id"] for p in q1_row["appeared_papers"]} == {p1_id, p2_id}
        assert executed_ops.count("SELECT") <= 3

        # Offering code resolution must also satisfy the <= 3 SELECT budget
        executed_ops.clear()
        offering_explorer = client.get("/api/subjects/PCC-IT502/explorer?mode=cross")
        assert offering_explorer.status_code == 200
        assert offering_explorer.json()["subject"]["official_code"] == "PCC-CS502"
        assert executed_ops.count("SELECT") <= 3

        executed_ops.clear()
        analytics = client.get("/api/subjects/PCC-CS502/analytics")
        assert analytics.status_code == 200
        assert analytics.json()["total_papers"] == 2
        assert analytics.json()["total_questions"] == 3
        assert executed_ops == ["SELECT", "SELECT"]

        # Verify search pagination is exact even when q1 has 2 topic mappings
        executed_ops.clear()
        page1 = client.get("/api/questions/search?limit=1&offset=0")
        assert page1.status_code == 200
        assert len(page1.json()) == 1
        assert executed_ops == ["SELECT", "SELECT"]

        page2 = client.get("/api/questions/search?limit=1&offset=1")
        assert page2.status_code == 200
        assert len(page2.json()) == 1
        assert page2.json()[0]["id"] != page1.json()[0]["id"]
    finally:
        event.remove(test_engine, "before_cursor_execute", _capture)

    with TestingSessionLocal() as db:
        events = list(db.scalars(select(AnalyticsEvent)).all())
        assert {e.event_type for e in events} >= {"paper_view", "subject_view"}
