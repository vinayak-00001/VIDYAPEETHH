from concurrent.futures import ThreadPoolExecutor
import threading
import time

from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy import func, select

from app.api.deps import get_ai_provider
from app.main import app
from app.models.academic import AiGeneratedAnswer
from app.schemas.ai_answer import AnswerSectionSchema, StructuredAnswerPayload
from app.services.ai_providers import (
    AiGenerationResult,
    AiProviderError,
    build_exam_prompt,
)
from tests.conftest import TestingSessionLocal


class CountingStubProvider:
    """Thread-safe stub AI provider simulating generation latency and counting calls."""

    provider_name = "gemini"
    model_name = "gemini-2.5-flash"

    def __init__(self, delay_seconds: float = 0.0) -> None:
        self.delay_seconds = delay_seconds
        self.calls: list[dict] = []
        self._lock = threading.Lock()

    def generate_answer(
        self,
        question_text: str,
        marks_target: int,
        subject_name: str,
        subject_code: str,
        topic_titles: list[str],
        language: str,
        answer_format: str,
    ) -> AiGenerationResult:
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        with self._lock:
            self.calls.append(
                {
                    "marks_target": marks_target,
                    "language": language,
                    "answer_format": answer_format,
                }
            )
        return AiGenerationResult(
            payload=StructuredAnswerPayload(
                structured_for_marks=marks_target,
                summary=f"Structured {marks_target}-mark summary ({language}).",
                sections=[
                    AnswerSectionSchema(
                        heading=f"Core Explanation ({marks_target} Marks)",
                        body=f"Exam-oriented answer for: {question_text}",
                        bullets=["Key point 1", "Key point 2"],
                    )
                ],
                exam_tips=["Highlight key formula."],
            ),
            provider=self.provider_name,
            model_name=self.model_name,
        )


class FailingStubProvider:
    provider_name = "gemini"
    model_name = "gemini-2.5-flash"

    def generate_answer(self, **kwargs) -> AiGenerationResult:
        raise AiProviderError("AI response failed Pydantic validation")


def _publish_one_question(client: TestClient, admin_headers: dict[str, str]) -> str:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (50, 60),
        "Group - B\n3. (a) Explain bias variance tradeoff in supervised learning. [5]",
        fontsize=10,
    )
    upload = client.post(
        "/api/admin/papers/upload",
        headers=admin_headers,
        files={"file": ("ml_paper.pdf", doc.tobytes(), "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "7",
            "subject_code": "PCC-CS701",
            "subject_name": "Machine Learning",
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
    return q_id


def test_mark_aware_prompt_scales_with_marks() -> None:
    p1 = build_exam_prompt("Define overfitting.", 1, "ML", "PEC-AI601", [], "en", "exam_structured")
    p5 = build_exam_prompt("Explain bias-variance.", 5, "ML", "PEC-AI601", [], "en", "exam_structured")
    p15 = build_exam_prompt("Derive backpropagation.", 15, "ML", "PEC-AI601", [], "en", "exam_structured")

    assert "2-3 sentence" in p1
    assert "3-5 clear points" in p5
    assert "long exam answer" in p15


def test_shared_cache_differentiation_and_admin_verification(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    q_id = _publish_one_question(client, admin_headers)
    stub = CountingStubProvider()
    app.dependency_overrides[get_ai_provider] = lambda: stub

    client.cookies.clear()

    # 1. First request (default 5 marks) -> cache miss, generates once
    r1 = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["cache_hit"] is False
    assert d1["verification_status"] == "ai_generated"
    assert d1["marks_target"] == 5
    assert d1["answer_payload"]["structured_for_marks"] == 5
    assert len(stub.calls) == 1

    # 2. Second request with identical params -> cache hit, provider NOT called again
    r2 = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5})
    assert r2.status_code == 200
    assert r2.json()["cache_hit"] is True
    assert r2.json()["id"] == d1["id"]
    assert len(stub.calls) == 1

    # 3. Different mark allocation (1 mark and 15 marks) -> generates distinct variants
    r_1m = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 1})
    assert r_1m.status_code == 200
    assert r_1m.json()["cache_hit"] is False
    assert r_1m.json()["marks_target"] == 1

    r_15m = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 15})
    assert r_15m.status_code == 200
    assert r_15m.json()["cache_hit"] is False
    assert r_15m.json()["marks_target"] == 15
    assert len(stub.calls) == 3

    # 4. List cached answers without triggering generation
    listed = client.get(f"/api/questions/{q_id}/answers")
    assert listed.status_code == 200
    assert [item["marks_target"] for item in listed.json()] == [1, 5, 15]

    # 5. Admin verifies the 5-mark answer
    verify = client.patch(
        f"/api/admin/answers/{d1['id']}",
        headers=admin_headers,
        json={"verification_status": "verified"},
    )
    assert verify.status_code == 200
    assert verify.json()["verification_status"] == "verified"


def test_concurrent_requests_prevent_duplicate_generation(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    q_id = _publish_one_question(client, admin_headers)
    stub = CountingStubProvider(delay_seconds=0.15)
    app.dependency_overrides[get_ai_provider] = lambda: stub
    client.cookies.clear()

    def _call() -> dict:
        resp = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 10})
        assert resp.status_code == 200
        return resp.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: _call(), range(4)))

    # Provider must only have been invoked ONCE across 4 concurrent requests
    assert len(stub.calls) == 1
    assert len({r["id"] for r in results}) == 1
    assert sum(1 for r in results if r["cache_hit"] is False) == 1
    assert sum(1 for r in results if r["cache_hit"] is True) == 3

    with TestingSessionLocal() as db:
        count = db.scalar(select(func.count(AiGeneratedAnswer.id)))
        assert count == 1


def test_invalid_ai_output_is_not_cached(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    q_id = _publish_one_question(client, admin_headers)
    app.dependency_overrides[get_ai_provider] = lambda: FailingStubProvider()
    client.cookies.clear()

    resp = client.post(f"/api/questions/{q_id}/answer", json={"marks_target": 5})
    assert resp.status_code == 503

    with TestingSessionLocal() as db:
        count = db.scalar(select(func.count(AiGeneratedAnswer.id)))
        assert count == 0
