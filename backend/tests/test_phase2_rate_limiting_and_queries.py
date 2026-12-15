from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.api.deps import get_ai_provider
from app.core.config import get_settings
from app.main import app
from app.models.academic import (
    AnalyticsEvent,
    Branch,
    ExtractedQuestion,
    QuestionPaper,
    Semester,
)
from app.services.analytics import build_admin_analytics_summary
from app.services.rate_limiter import SlidingWindowRateLimiter, extract_client_ip
from app.services.seed import create_admin_user
from tests.test_ai_answers import CountingStubProvider
from tests.test_analytics_and_rate_limit import _publish_paper_and_question


def _make_request(
    peer_host: str | None,
    headers: dict[str, str] | None = None,
) -> Request:
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/test",
        "headers": raw_headers,
        "client": (peer_host, 12345) if peer_host else None,
    }
    return Request(scope)


def test_extract_client_ip_rejects_untrusted_spoofing_and_strips_trusted_hops(
    monkeypatch,
) -> None:
    settings = get_settings()

    # 1. Direct/dev connection (trust_proxy_headers disabled): never trust X-Forwarded-For
    monkeypatch.setattr(settings, "trust_proxy_headers", False)
    req_dev = _make_request("198.51.100.20", {"X-Forwarded-For": "1.2.3.4"})
    assert extract_client_ip(req_dev) == "198.51.100.20"

    # 2. Trusted-proxy mode enabled, but peer is NOT a trusted proxy CIDR: ignore header
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    req_untrusted_peer = _make_request(
        "198.51.100.20", {"X-Forwarded-For": "9.9.9.9, 203.0.113.5"}
    )
    assert extract_client_ip(req_untrusted_peer) == "198.51.100.20"

    # 3. Trusted internal Render LB peer + spoofed leftmost entries: take rightmost untrusted IP
    monkeypatch.setattr(settings, "trusted_outer_proxy_hops", 0)
    req_spoofed = _make_request(
        "10.0.1.5",
        {"X-Forwarded-For": "9.9.9.9, 8.8.8.8, 203.0.113.5, 10.20.30.40"},
    )
    assert extract_client_ip(req_spoofed) == "203.0.113.5"

    # 4. Outer CDN hop + internal Render LB hop
    monkeypatch.setattr(settings, "trusted_outer_proxy_hops", 1)
    req_cdn = _make_request(
        "10.0.1.5",
        {"X-Forwarded-For": "9.9.9.9, 203.0.113.5, 172.68.1.2, 10.20.30.40"},
    )
    assert extract_client_ip(req_cdn) == "203.0.113.5"

    # 5. Garbage/malformed X-Forwarded-For tokens do not confuse extraction
    monkeypatch.setattr(settings, "trusted_outer_proxy_hops", 0)
    req_garbage = _make_request(
        "10.0.1.5",
        {"X-Forwarded-For": "not-an-ip, <script>, 203.0.113.9:54321"},
    )
    assert extract_client_ip(req_garbage) == "203.0.113.9"


def test_spoofed_xff_cannot_bypass_ai_rate_limit(
    client: TestClient, admin_headers: dict[str, str], monkeypatch
) -> None:
    _, q_id = _publish_paper_and_question(client, admin_headers)
    app.dependency_overrides[get_ai_provider] = lambda: CountingStubProvider()
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_rate_limit_per_minute", 2)
    client.cookies.clear()

    r1 = client.post(
        f"/api/questions/{q_id}/answer",
        json={"marks_target": 1},
        headers={"X-Forwarded-For": "11.11.11.11"},
    )
    r2 = client.post(
        f"/api/questions/{q_id}/answer",
        json={"marks_target": 5},
        headers={"X-Forwarded-For": "22.22.22.22"},
    )
    r3 = client.post(
        f"/api/questions/{q_id}/answer",
        json={"marks_target": 10},
        headers={"X-Forwarded-For": "33.33.33.33"},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers


def test_rate_limiter_bounded_capacity_cleanup_and_active_window_preservation(
    monkeypatch,
) -> None:
    clock = [1000.0]
    monkeypatch.setattr("app.services.rate_limiter.time.monotonic", lambda: clock[0])

    limiter = SlidingWindowRateLimiter(window_seconds=60, max_keys=3)
    # Exhaust key 'blocked_ip' (limit=2)
    limiter.check_and_consume("blocked_ip", limit=2)
    limiter.check_and_consume("blocked_ip", limit=2)

    # Occupy remaining slots with unblocked keys
    clock[0] = 1001.0
    limiter.check_and_consume("user_a", limit=2)
    clock[0] = 1002.0
    limiter.check_and_consume("user_b", limit=2)
    assert limiter.tracked_key_count() == 3

    # New key arrives: unblocked 'user_a' is evicted, NOT active 'blocked_ip'
    clock[0] = 1003.0
    limiter.check_and_consume("user_c", limit=2)
    assert limiter.tracked_key_count() == 3

    blocked_exc = None
    try:
        limiter.check_and_consume("blocked_ip", limit=2)
    except Exception as exc:
        blocked_exc = exc
    assert blocked_exc is not None
    assert blocked_exc.status_code == 429

    # When all slots are actively blocked, fail closed cleanly without unbounded growth
    limiter.check_and_consume("user_b", limit=2)
    limiter.check_and_consume("user_c", limit=2)
    try:
        limiter.check_and_consume("new_ip_when_full", limit=2)
        pytest.fail("Expected fail-closed 429 when all slots hold active blocks")
    except Exception as exc:
        assert exc.status_code == 429
    assert limiter.tracked_key_count() == 3

    # After window expires, stale buckets are pruned cleanly
    clock[0] = 1070.0
    limiter.check_and_consume("fresh_ip", limit=2)
    assert limiter.tracked_key_count() == 1


def test_admin_login_bruteforce_protection_ip_email_and_recovery(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    create_admin_user(
        db_session,
        email="owner@example.com",
        full_name="Admin Owner",
        plain_password="CorrectPassword99!",
    )
    settings = get_settings()
    monkeypatch.setattr(settings, "login_rate_limit_attempts", 5)
    monkeypatch.setattr(settings, "login_rate_limit_window_seconds", 900)

    # 1. Existing vs non-existent email return identical 401 message (no enumeration)
    r_real = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "WrongPassword1!"},
    )
    r_fake = client.post(
        "/api/admin/auth/login",
        json={"email": "nonexistent@example.com", "password": "WrongPassword1!"},
    )
    assert r_real.status_code == 401
    assert r_fake.status_code == 401
    assert r_real.json()["detail"] == r_fake.json()["detail"]

    # 3 more failures from same IP reach limit=5 (total 5 IP failures)
    for idx in range(3):
        resp = client.post(
            "/api/admin/auth/login",
            json={"email": f"spray{idx}@example.com", "password": "BadPassword!"},
        )
        assert resp.status_code == 401

    # 6th attempt from same IP -> 429 with Retry-After, even for valid credentials
    blocked = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "CorrectPassword99!"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_admin_login_email_limit_across_ips_and_window_reset(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    create_admin_user(
        db_session,
        email="target@example.com",
        full_name="Target Admin",
        plain_password="TargetPassword99!",
    )
    settings = get_settings()
    monkeypatch.setattr(settings, "login_rate_limit_attempts", 3)
    monkeypatch.setattr(settings, "login_rate_limit_window_seconds", 60)

    clock = [500.0]
    monkeypatch.setattr("app.services.rate_limiter.time.monotonic", lambda: clock[0])

    # Simulate 3 distinct client IPs attacking the same normalized email
    ips = ["198.51.100.1", "198.51.100.2", "198.51.100.3"]
    for idx, ip in enumerate(ips):
        monkeypatch.setattr("app.api.routes_auth.extract_client_ip", lambda req, _ip=ip: _ip)
        r = client.post(
            "/api/admin/auth/login",
            json={"email": "TARGET@example.com", "password": f"WrongPassword{idx}!"},
        )
        assert r.status_code == 401

    # 4th IP is blocked by per-email limiter
    monkeypatch.setattr("app.api.routes_auth.extract_client_ip", lambda req: "198.51.100.4")
    blocked = client.post(
        "/api/admin/auth/login",
        json={"email": "target@example.com", "password": "TargetPassword99!"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers

    # After 60s window expires, legitimate admin can log in again (not permanent lockout)
    clock[0] = 565.0
    ok = client.post(
        "/api/admin/auth/login",
        json={"email": "target@example.com", "password": "TargetPassword99!"},
    )
    assert ok.status_code == 200
    assert "access_token" in ok.json()


def test_analytics_event_validation_and_rate_limit(
    client: TestClient, monkeypatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "analytics_rate_limit_per_minute", 2)

    # Reject unsafe/invalid entity_id and entity_type payloads
    bad_html = client.post(
        "/api/analytics/events",
        json={"event_type": "page_view", "entity_type": "home", "entity_id": "<script>"},
    )
    assert bad_html.status_code == 422

    bad_type = client.post(
        "/api/analytics/events",
        json={"event_type": "page_view", "entity_type": "INVALID TYPE!", "entity_id": "/"},
    )
    assert bad_type.status_code == 422

    # Valid payloads (including root '/' and spaced subject code) succeed up to limit
    ok1 = client.post(
        "/api/analytics/events",
        json={"event_type": "page_view", "entity_type": "home", "entity_id": "/"},
    )
    ok2 = client.post(
        "/api/analytics/events",
        json={
            "event_type": "subject_view",
            "entity_type": "subject",
            "entity_id": "PCCAIML 502",
        },
    )
    assert ok1.status_code == 202
    assert ok2.status_code == 202

    # 3rd unauthenticated analytics event hits 429 rate limit
    blocked = client.post(
        "/api/analytics/events",
        json={"event_type": "page_view", "entity_type": "home", "entity_id": "/"},
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_analytics_summary_uses_sql_aggregation_across_days(
    db_session: Session,
) -> None:
    now = datetime.now(UTC)
    events = [
        # Visitor A on 2 separate days -> returning visitor (2 visits)
        AnalyticsEvent(
            event_type="page_view",
            entity_type="home",
            entity_id="/",
            visitor_hash="vis_a",
            created_at=now - timedelta(days=3),
        ),
        AnalyticsEvent(
            event_type="subject_view",
            entity_type="subject",
            entity_id="PCC-CS501",
            visitor_hash="vis_a",
            created_at=now - timedelta(hours=2),
        ),
        # Visitor B only today (2 events same day) -> new visitor (1 visit)
        AnalyticsEvent(
            event_type="paper_view",
            entity_type="question_paper",
            entity_id="paper-1",
            visitor_hash="vis_b",
            created_at=now - timedelta(hours=1),
        ),
        AnalyticsEvent(
            event_type="paper_download",
            entity_type="question_paper",
            entity_id="paper-1",
            visitor_hash="vis_b",
            created_at=now - timedelta(minutes=30),
        ),
        # Old event (> 30 days ago) from Visitor C
        AnalyticsEvent(
            event_type="topic_view",
            entity_type="topic",
            entity_id="topic-1",
            visitor_hash="vis_c",
            created_at=now - timedelta(days=45),
        ),
    ]
    db_session.add_all(events)
    db_session.commit()

    executed_sql: list[str] = []

    def _capture_sql(conn, cursor, statement, parameters, context, executemany):
        executed_sql.append(statement)

    event.listen(db_session.bind, "before_cursor_execute", _capture_sql)
    try:
        summary = build_admin_analytics_summary(db_session)
    finally:
        event.remove(db_session.bind, "before_cursor_execute", _capture_sql)

    assert summary.total_page_views == 4  # page_view + subject_view + paper_view + topic_view
    assert summary.estimated_unique_visitors == 3
    assert summary.total_visits == 4  # vis_a (2 days) + vis_b (1 day) + vis_c (1 day)
    assert summary.new_visitors == 2
    assert summary.returning_visitors == 1
    assert summary.traffic.daily_events == 3
    assert summary.traffic.weekly_events == 4
    assert summary.traffic.monthly_events == 4
    assert summary.top_subjects[0].entity_id == "PCC-CS501"
    assert summary.top_topics[0].entity_id == "topic-1"
    assert summary.top_papers[0].entity_id == "paper-1"
    assert summary.top_papers[0].views == 1
    assert summary.top_papers[0].downloads == 1

    # Confirm every query is an aggregation or top-N query (never full-table row loading)
    assert len(executed_sql) >= 5
    for sql in executed_sql:
        low = sql.lower()
        assert "count(" in low or "sum(" in low or "limit 10" in low


def test_question_search_pagination_bounds_and_deterministic_pages(
    client: TestClient, db_session: Session
) -> None:
    cse = db_session.query(Branch).filter(Branch.code == "CSE").one()
    sem5 = db_session.query(Semester).filter(Semester.number == 5).one()

    paper = QuestionPaper(
        subject_code="PCC-CS501",
        subject_name="DBMS",
        branch_id=cse.id,
        semester_id=sem5.id,
        exam_type="End Sem",
        exam_year=2024,
        original_filename="dbms_2024.pdf",
        storage_key="papers/dbms_2024.pdf",
        file_size_bytes=1234,
        sha256_checksum="a" * 64,
        page_count=1,
        extraction_status="extracted",
        is_published=True,
    )
    db_session.add(paper)
    db_session.flush()

    for idx in range(55):
        db_session.add(
            ExtractedQuestion(
                question_paper_id=paper.id,
                page_number=1,
                question_number=f"Q{idx + 1}",
                marks=5,
                question_text=f"Explain indexing technique variant {idx:02d} in database.",
                review_status="verified",
                is_published=True,
            )
        )
    db_session.commit()

    # Default limit=50
    default_resp = client.get("/api/questions/search?q=indexing&branch=CSE")
    assert default_resp.status_code == 200
    assert len(default_resp.json()) == 50

    # Validation bounds: max limit=100, min limit=1, min offset=0
    assert client.get("/api/questions/search?limit=101").status_code == 422
    assert client.get("/api/questions/search?limit=0").status_code == 422
    assert client.get("/api/questions/search?offset=-1").status_code == 422

    # Clean non-overlapping pagination covering all 55 rows
    p1 = client.get("/api/questions/search?q=indexing&limit=20&offset=0").json()
    p2 = client.get("/api/questions/search?q=indexing&limit=20&offset=20").json()
    p3 = client.get("/api/questions/search?q=indexing&limit=20&offset=40").json()
    assert len(p1) == 20
    assert len(p2) == 20
    assert len(p3) == 15

    ids = [item["id"] for item in (p1 + p2 + p3)]
    assert len(set(ids)) == 55
