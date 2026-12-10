from fastapi.testclient import TestClient
import pymupdf


def _make_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), "\n".join(lines), fontsize=10)
    return doc.tobytes()


def test_cross_branch_mapping_similarity_search_and_analytics(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # 1. Create Machine Learning subject with two branch/semester offerings
    subj_resp = client.post(
        "/api/admin/subjects",
        headers=admin_headers,
        json={
            "official_code": "PEC-AI601",
            "official_name": "Machine Learning",
            "offerings": [
                {"branch_code": "AIML", "semester_number": 5, "offering_code": "PEC-AI502"},
                {"branch_code": "CSE", "semester_number": 7, "offering_code": "PCC-CS701"},
            ],
        },
    )
    assert subj_resp.status_code == 201

    # 2. Add active syllabus version with topics
    syl_resp = client.post(
        "/api/admin/subjects/PEC-AI601/syllabi",
        headers=admin_headers,
        json={
            "version_label": "MAKAUT R23",
            "effective_year": 2023,
            "is_active": True,
            "topics": [
                {
                    "module_number": 1,
                    "title": "Module 1: Supervised Learning",
                    "description": "Bias variance tradeoff linear regression overfitting",
                },
                {
                    "module_number": 4,
                    "title": "Module 4: Unsupervised Learning & Clustering",
                    "description": "K-Means clustering algorithm PCA dimensionality",
                },
            ],
        },
    )
    assert syl_resp.status_code == 201
    topics = syl_resp.json()["topics"]
    mod1_id = topics[0]["id"]

    # 3. Upload, extract & auto-map 2023 CSE Sem 7 paper
    cse_pdf = _make_pdf(
        [
            "Group — B",
            "3. (a) Explain bias variance tradeoff overfitting in supervised learning. [5]",
            "5. (a) Describe K-Means clustering algorithm step by step. [10]",
        ]
    )
    p1 = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("cse_2023.pdf", cse_pdf, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]
    ext1 = client.post(f"/api/admin/papers/{p1_id}/extract", headers=admin_headers)
    assert ext1.status_code == 200
    assert ext1.json()["extracted_count"] == 2

    map1 = client.post(f"/api/admin/papers/{p1_id}/auto-map", headers=admin_headers)
    assert map1.status_code == 200
    assert map1.json()["mappings_created"] >= 2
    assert map1.json()["similarity_links_created"] == 0

    # 4. Later upload, extract & auto-map 2022 AIML Sem 5 paper with identical question
    aiml_pdf = _make_pdf(
        [
            "Group — B",
            "2. (a) Explain bias variance tradeoff overfitting in supervised learning. [5]",
        ]
    )
    p2 = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("aiml_2022.pdf", aiml_pdf, "application/pdf")},
        data={
            "branch_code": "AIML",
            "semester_number": "5",
            "subject_code": "PEC-AI502",
            "subject_name": "Machine Learning",
            "exam_type": "End Sem",
            "exam_year": "2022",
        },
    )
    assert p2.status_code == 201
    p2_id = p2.json()["id"]
    ext2 = client.post(f"/api/admin/papers/{p2_id}/extract", headers=admin_headers)
    assert ext2.status_code == 200
    assert ext2.json()["extracted_count"] == 1

    map2 = client.post(f"/api/admin/papers/{p2_id}/auto-map", headers=admin_headers)
    assert map2.status_code == 200
    assert map2.json()["mappings_created"] >= 1
    assert map2.json()["similarity_links_created"] == 1

    # Verify & publish all questions and both papers, and confirm similarity link
    for pid in (p1_id, p2_id):
        assert (
            client.patch(
                f"/api/admin/papers/{pid}/publish?is_published=true",
                headers=admin_headers,
            ).status_code
            == 200
        )
        qs = client.get(f"/api/admin/papers/{pid}/questions", headers=admin_headers).json()
        for q in qs:
            assert (
                client.patch(
                    f"/api/admin/questions/{q['id']}",
                    headers=admin_headers,
                    json={"review_status": "verified", "is_published": True},
                ).status_code
                == 200
            )

    # Confirm any pending mappings in review queue
    pending = client.get("/api/admin/reviews/mappings", headers=admin_headers).json()
    for m in pending:
        assert (
            client.patch(
                f"/api/admin/mappings/{m['id']}",
                headers=admin_headers,
                json={"needs_review": False},
            ).status_code
            == 200
        )

    # Confirm the similarity link directly via DB query so appeared_count reflects both papers
    from sqlalchemy import select
    from app.models.academic import QuestionSimilarityLink
    from tests.conftest import TestingSessionLocal

    with TestingSessionLocal() as db:
        link = db.scalar(select(QuestionSimilarityLink))
        assert link is not None
        assert link.similarity_type == "identical"
        link_id = link.id

    assert (
        client.patch(
            f"/api/admin/similarity/{link_id}",
            headers=admin_headers,
            json={"similarity_type": "identical", "is_confirmed": True},
        ).status_code
        == 200
    )

    # 6. Public Cross-Branch Explorer (student guest access)
    client.cookies.clear()
    cross = client.get(f"/api/subjects/PEC-AI601/explorer?mode=cross&topic_id={mod1_id}")
    assert cross.status_code == 200
    cross_data = cross.json()
    assert len(cross_data["questions"]) == 2
    years_present = {q["source_year"] for q in cross_data["questions"]}
    assert years_present == {2023, 2022}

    # Check deterministic appeared_papers list sorted newest first
    first_q = cross_data["questions"][0]
    assert first_q["appeared_count"] == 2
    assert [p["exam_year"] for p in first_q["appeared_papers"]] == [2023, 2022]

    # 7. Public Strict Branch/Sem Filter
    strict = client.get(
        "/api/subjects/PEC-AI601/explorer?mode=strict&branch=AIML&semester=5"
    )
    assert strict.status_code == 200
    strict_qs = strict.json()["questions"]
    assert len(strict_qs) == 1
    assert strict_qs[0]["source_branch"] == "AIML"
    assert strict_qs[0]["source_semester"] == 5

    # 8. Deterministic Subject Analytics & Keyword Search
    analytics = client.get("/api/subjects/PEC-AI601/analytics")
    assert analytics.status_code == 200
    stats = analytics.json()
    assert stats["total_papers"] == 2
    assert stats["total_questions"] == 3
    assert stats["marks_distribution"] == {"5": 2, "10": 1}

    search = client.get("/api/questions/search?q=clustering&branch=CSE")
    assert search.status_code == 200
    assert len(search.json()) == 1
    assert search.json()[0]["marks"] == 10
