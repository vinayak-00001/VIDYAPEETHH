from fastapi.testclient import TestClient
import pymupdf

from app.api.deps import get_ai_provider
from app.core.config import get_settings
from app.main import app
from tests.test_ai_answers import CountingStubProvider


def _publish_paper_and_question(
    client: TestClient, admin_headers: dict[str, str]
) -> tuple[str, str]:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (50, 60),
        "Group - B\n2. (a) Explain normalization and BCNF. [5]",
        fontsize=10,
    )
    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("dbms_2023.pdf", doc.tobytes(), "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "subject_code": "PCC-CS501",
            "subject_name": "Database Management Systems",
            "exam_type": "End Sem",
            "exam_year": "2023",
        },
    )
    assert upload.status_code == 201
    paper_id = upload.json()["id"]

    ext = client.post(f"/api/admin/papers/{paper_id}/extract", headers=admin_headers)
    assert ext.status_code == 200
    q_id = ext.json()["questions"][0]["id"]

    assert (
        client.patch(
            f"/api/admin/papers/{paper_id}/publish?is_published=true",
            headers=admin_headers,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/admin/questions/{q_id}",
            headers=admin_headers,
            json={"review_status": "verified", "is_published": True},
        ).status_code
        == 200
    )
    return paper_id, q_id


def test_private_analytics_and_admin_review_queue(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    paper_id, q_id = _publish_paper_and_question(client, admin_headers)
    stub = CountingStubProvider()
    app.dependency_overrides[get_ai_provider] = lambda: stub

    # Private analytics must reject unauthenticated guests
    client.cookies.clear()
    unauth = client.get("/api/admin/analytics/summary")
    assert unauth.status_code == 401

    # Simulate two distinct guest visitors viewing & downloading the paper
    assert (
        client.get(
            f"/api/papers/{paper_id}",
            headers={"User-Agent": "StudentBrowserA/1.0", "X-Forwarded-For": "10.0.0.1"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/papers/{paper_id}/pdf?download=true",
            headers={"User-Agent": "StudentBrowserA/1.0", "X-Forwarded-For": "10.0.0.1"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/analytics/events",
            json={"event_type": "page_view", "entity_type": "home", "entity_id": "/"},
            headers={"User-Agent": "StudentBrowserB/1.0", "X-Forwarded-For": "10.0.0.2"},
        ).status_code
        == 202
    )

    # Generate an AI answer (status starts as ai_generated)
    ans = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5})
    assert ans.status_code == 200
    answer_id = ans.json()["id"]

    # Admin checks pending answer review queue
    queue = client.get("/api/admin/reviews/answers?status_filter=ai_generated", headers=admin_headers)
    assert queue.status_code == 200
    assert len(queue.json()) == 1
    assert queue.json()[0]["id"] == answer_id

    # Admin verifies the answer -> removed from ai_generated queue
    assert (
        client.patch(
            f"/api/admin/answers/{answer_id}",
            headers=admin_headers,
            json={"verification_status": "verified"},
        ).status_code
        == 200
    )
    queue_after = client.get(
        "/api/admin/reviews/answers?status_filter=ai_generated", headers=admin_headers
    )
    assert queue_after.status_code == 200
    assert queue_after.json() == []

    # Admin checks analytics summary
    summary = client.get("/api/admin/analytics/summary", headers=admin_headers)
    assert summary.status_code == 200
    data = summary.json()
    assert data["total_page_views"] == 2
    assert data["estimated_unique_visitors"] == 2
    assert data["total_visits"] == 2
    assert data["new_visitors"] == 2
    assert data["traffic"]["daily_events"] == 3
    assert data["top_papers"][0]["entity_id"] == paper_id
    assert data["top_papers"][0]["views"] == 1
    assert data["top_papers"][0]["downloads"] == 1
    assert data["ai_cache_by_status"] == {"verified": 1}


def test_ai_rate_limit_blocks_excess_uncached_calls_but_allows_cache_hits(
    client: TestClient, admin_headers: dict[str, str], monkeypatch
) -> None:
    _, q_id = _publish_paper_and_question(client, admin_headers)
    stub = CountingStubProvider()
    app.dependency_overrides[get_ai_provider] = lambda: stub

    settings = get_settings()
    monkeypatch.setattr(settings, "ai_rate_limit_per_minute", 2)

    client.cookies.clear()

    # Two uncached generations succeed (1 mark and 5 marks)
    assert (
        client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 1}).status_code
        == 200
    )
    assert (
        client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5}).status_code
        == 200
    )

    # Cached 5-mark hit still succeeds without consuming quota
    cached = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5})
    assert cached.status_code == 200
    assert cached.json()["cache_hit"] is True

    # Third uncached generation (15 marks) exceeds limit -> 429 Too Many Requests
    blocked = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 15})
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
