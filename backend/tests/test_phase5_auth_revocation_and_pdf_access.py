from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import jwt
import pymupdf
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, decode_access_token, hash_password
from app.services.seed import create_admin_user
from tests.conftest import TEST_DATABASE_URL, test_engine


def _make_pdf_bytes(text_body: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text_body, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def _alembic_test_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    return cfg


def test_alembic_migration_adds_token_version_default_1_for_existing_admins() -> None:
    """Verify existing pre-migration admin rows backfill token_version=1 cleanly."""
    with test_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT ALL ON SCHEMA public TO PUBLIC;"))

    cfg = _alembic_test_config()
    try:
        # Upgrade to RLS migration BEFORE token_version exists
        command.upgrade(cfg, "c7d8e9f0a1b2")
        with test_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO admin_users (id, email, full_name, password_hash, is_active, created_at)
                    VALUES (
                        '11111111-1111-1111-1111-111111111111',
                        'legacy-admin@example.com',
                        'Legacy Admin',
                        :ph,
                        true,
                        NOW()
                    )
                    """
                ),
                {"ph": hash_password("LegacyPass99!")},
            )

        # Upgrade to Phase 5 head -> existing row gets token_version=1
        command.upgrade(cfg, "head")
        with test_engine.connect() as conn:
            tv = conn.execute(
                text(
                    "SELECT token_version FROM admin_users WHERE email = 'legacy-admin@example.com'"
                )
            ).scalar()
            assert tv == 1

        # Downgrade reversibly drops column
        command.downgrade(cfg, "c7d8e9f0a1b2")
        with test_engine.connect() as conn:
            cols = {
                r[0]
                for r in conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns WHERE table_name = 'admin_users'"
                    )
                ).all()
            }
            assert "token_version" not in cols
    finally:
        with test_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT ALL ON SCHEMA public TO PUBLIC;"))


def test_jwt_requires_valid_tv_rejects_expired_and_legacy_tokens(
    client: TestClient, db_session: Session
) -> None:
    admin = create_admin_user(
        db_session,
        email="owner@example.com",
        full_name="Owner",
        plain_password="StrongPassword99!",
    )
    settings = get_settings()

    # 1. Expired JWT rejected
    expired_token = create_access_token(
        str(admin.id), token_version=admin.token_version, expires_minutes=-5
    )
    assert decode_access_token(expired_token) is None
    assert (
        client.get(
            "/api/admin/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
        ).status_code
        == 401
    )

    # 2. Legacy/tampered JWT missing integer 'tv' claim or boolean 'tv' rejected
    missing_tv_token = jwt.encode(
        {"sub": str(admin.id), "role": "admin"},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    bool_tv_token = jwt.encode(
        {"sub": str(admin.id), "role": "admin", "tv": True},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(missing_tv_token) is None
    assert decode_access_token(bool_tv_token) is None
    assert (
        client.get(
            "/api/admin/auth/me",
            headers={"Authorization": f"Bearer {missing_tv_token}"},
        ).status_code
        == 401
    )


def test_logout_revokes_all_admin_bearer_sessions_and_protects_admin_and_draft_pdfs(
    client: TestClient, db_session: Session
) -> None:
    create_admin_user(
        db_session,
        email="owner@example.com",
        full_name="Owner",
        plain_password="StrongPassword99!",
    )

    # Session 1 & Session 2 login before logout
    login1 = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword99!"},
    )
    assert login1.status_code == 200
    token1 = login1.json()["access_token"]
    payload1 = decode_access_token(token1)
    assert payload1 is not None and payload1["tv"] == 1

    login2 = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword99!"},
    )
    assert login2.status_code == 200
    token2 = login2.json()["access_token"]
    assert decode_access_token(token2)["tv"] == 1  # type: ignore[index]

    h1 = {"Authorization": f"Bearer {token1}"}
    h2 = {"Authorization": f"Bearer {token2}"}

    # Seed subject + syllabus PDF + draft paper + published paper using session 1
    assert (
        client.post(
            "/api/admin/subjects",
            headers=h1,
            json={"official_code": "PCC-CS501", "official_name": "DBMS", "offerings": []},
        ).status_code
        == 201
    )
    syl_up = client.post(
        "/api/admin/subjects/PCC-CS501/syllabi/upload-pdf",
        headers=h1,
        files={"file": ("syl.pdf", _make_pdf_bytes("Module 1: Intro"), "application/pdf")},
        data={"version_label": "MAKAUT R23", "effective_year": "2023"},
    )
    assert syl_up.status_code == 201
    sv_id = syl_up.json()["id"]

    draft_bytes = _make_pdf_bytes("1. Confidential unpublished draft Q1 [5]")
    draft_up = client.post(
        "/api/admin/papers/upload",
        headers=h1,
        files={"file": ("draft.pdf", draft_bytes, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "subject_code": "PCC-CS501",
            "subject_name": "DBMS",
            "exam_type": "End Sem",
            "exam_year": "2025",
        },
    )
    assert draft_up.status_code == 201
    draft_id = draft_up.json()["id"]

    pub_bytes = _make_pdf_bytes("1. Public released Q1 [5]")
    pub_up = client.post(
        "/api/admin/papers/upload",
        headers=h1,
        files={"file": ("pub.pdf", pub_bytes, "application/pdf")},
        data={
            "branch_code": "CSE",
            "semester_number": "5",
            "subject_code": "PCC-CS501",
            "subject_name": "DBMS",
            "exam_type": "End Sem",
            "exam_year": "2024",
        },
    )
    assert pub_up.status_code == 201
    pub_id = pub_up.json()["id"]
    assert (
        client.patch(
            f"/api/admin/papers/{pub_id}/publish?is_published=true", headers=h1
        ).status_code
        == 200
    )

    # Clear cookie jar so tests strictly validate Bearer token authorization
    client.cookies.clear()

    # Active admin Bearer can access protected syllabus PDF & unpublished draft paper PDF
    assert client.get(f"/api/admin/syllabi/{sv_id}/pdf", headers=h1).status_code == 200
    assert client.get(f"/api/papers/{draft_id}/pdf", headers=h1).status_code == 200
    assert client.get(f"/api/papers/{draft_id}", headers=h1).status_code == 200

    # Guest (no token) is blocked from syllabus PDF (401) and draft PDF (404), allowed published PDF (200)
    assert client.get(f"/api/admin/syllabi/{sv_id}/pdf").status_code == 401
    assert client.get(f"/api/papers/{draft_id}/pdf").status_code == 404
    assert client.get(f"/api/papers/{pub_id}/pdf").status_code == 200

    # Session 1 calls logout -> increments token_version in DB, invalidating token1 AND token2
    logout = client.post("/api/admin/auth/logout", headers=h1)
    assert logout.status_code == 200
    client.cookies.clear()

    for revoked_headers in (h1, h2):
        assert client.get("/api/admin/auth/me", headers=revoked_headers).status_code == 401
        assert client.get("/api/admin/papers", headers=revoked_headers).status_code == 401
        assert (
            client.get(f"/api/admin/syllabi/{sv_id}/pdf", headers=revoked_headers).status_code
            == 401
        )
        # get_optional_admin ignores revoked token -> unpublished draft PDF hidden (404)!
        assert (
            client.get(f"/api/papers/{draft_id}/pdf", headers=revoked_headers).status_code
            == 404
        )

    # Re-login issues tv=2 and restores full admin access
    login3 = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword99!"},
    )
    assert login3.status_code == 200
    token3 = login3.json()["access_token"]
    assert decode_access_token(token3)["tv"] == 2  # type: ignore[index]
    h3 = {"Authorization": f"Bearer {token3}"}
    assert client.get("/api/admin/auth/me", headers=h3).status_code == 200
    assert client.get(f"/api/admin/syllabi/{sv_id}/pdf", headers=h3).status_code == 200
