from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.security import hash_password
from app.models.academic import (
    AdminUser,
    AnalyticsEvent,
    Branch,
    ExtractedQuestion,
    QuestionPaper,
    Semester,
)
from app.services.seed import seed_academic_reference_data
from tests.conftest import TEST_DATABASE_URL, TestingSessionLocal, test_engine

EXPECTED_17_TABLES = {
    "admin_users",
    "ai_generated_answers",
    "alembic_version",
    "analytics_events",
    "answer_variants",
    "branches",
    "document_page_extractions",
    "extracted_questions",
    "question_papers",
    "question_similarity_links",
    "question_topic_mappings",
    "semesters",
    "subject_offerings",
    "subjects",
    "syllabus_topic_nodes",
    "syllabus_topics",
    "syllabus_versions",
}


def _alembic_test_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    return cfg


def test_alembic_rls_migration_upgrade_downgrade_and_17_tables_coverage() -> None:
    """Verify full Alembic schema build -> RLS lockdown -> reversible downgrade on disposable test DB."""
    with test_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

    cfg = _alembic_test_config()
    try:
        command.upgrade(cfg, "head")

        with test_engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT tablename, rowsecurity
                    FROM pg_tables
                    WHERE schemaname = 'public'
                    ORDER BY tablename
                    """
                )
            ).all()
            table_rls = {name: bool(rls) for name, rls in rows}
            assert set(table_rls.keys()) == EXPECTED_17_TABLES
            assert all(table_rls.values()), f"Tables missing RLS: {table_rls}"

            public_grants = conn.execute(
                text(
                    """
                    SELECT grantee, table_name
                    FROM information_schema.role_table_grants
                    WHERE table_schema = 'public'
                      AND grantee IN ('PUBLIC', 'anon', 'authenticated')
                    """
                )
            ).all()
            assert public_grants == []

        # Verify downgrade cleanly disables RLS and upgrade re-enables cleanly
        command.downgrade(cfg, "b2c3d4e5f6a1")
        with test_engine.connect() as conn:
            rls_after_down = conn.execute(
                text(
                    "SELECT bool_or(rowsecurity) FROM pg_tables WHERE schemaname = 'public'"
                )
            ).scalar()
            assert not rls_after_down

        command.upgrade(cfg, "c7d8e9f0a1b2")
        with test_engine.connect() as conn:
            rls_after_reup = conn.execute(
                text(
                    "SELECT bool_and(rowsecurity) FROM pg_tables WHERE schemaname = 'public'"
                )
            ).scalar()
            assert rls_after_reup is True
    finally:
        # Clean schema so autouse conftest fixture rebuilds SQLAlchemy tables cleanly
        with test_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))


def test_rls_and_revoked_grants_block_anon_and_authenticated_while_preserving_backend(
    client: TestClient,
) -> None:
    """Simulate Supabase anon/authenticated roles & non-super backend role against RLS-locked DB."""
    suffix = uuid.uuid4().hex[:8]
    anon_role = f"tmp_anon_{suffix}"
    auth_role = f"tmp_auth_{suffix}"
    backend_role = f"tmp_backend_{suffix}"

    with test_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

    cfg = _alembic_test_config()
    try:
        command.upgrade(cfg, "head")

        # Seed realistic data including admin, private analytics, draft paper, and published paper
        with TestingSessionLocal() as db:
            seed_academic_reference_data(db)
            cse = db.query(Branch).filter(Branch.code == "CSE").one()
            sem5 = db.query(Semester).filter(Semester.number == 5).one()

            admin = AdminUser(
                email="rls-admin@example.com",
                full_name="RLS Admin",
                password_hash=hash_password("StrongAdminPass99!"),
                is_active=True,
            )
            db.add(admin)
            db.flush()

            draft_paper = QuestionPaper(
                subject_code="PCC-CS501",
                subject_name="DBMS",
                branch_id=cse.id,
                semester_id=sem5.id,
                exam_type="End Sem",
                exam_year=2024,
                original_filename="draft_secret.pdf",
                storage_key="papers/draft_secret.pdf",
                file_size_bytes=100,
                sha256_checksum="d" * 64,
                page_count=1,
                extraction_status="extracted",
                is_published=False,
                uploaded_by_admin_id=admin.id,
            )
            pub_paper = QuestionPaper(
                subject_code="PCC-CS501",
                subject_name="DBMS",
                branch_id=cse.id,
                semester_id=sem5.id,
                exam_type="End Sem",
                exam_year=2023,
                original_filename="published_dbms.pdf",
                storage_key="papers/published_dbms.pdf",
                file_size_bytes=100,
                sha256_checksum="p" * 64,
                page_count=1,
                extraction_status="extracted",
                is_published=True,
                uploaded_by_admin_id=admin.id,
            )
            db.add_all([draft_paper, pub_paper])
            db.flush()

            db.add_all(
                [
                    ExtractedQuestion(
                        question_paper_id=draft_paper.id,
                        page_number=1,
                        question_number="1a",
                        marks=5,
                        question_text="Secret unpublished draft question.",
                        review_status="draft",
                        is_published=False,
                    ),
                    ExtractedQuestion(
                        question_paper_id=pub_paper.id,
                        page_number=1,
                        question_number="1b",
                        marks=5,
                        question_text="Published normalization question.",
                        review_status="verified",
                        is_published=True,
                    ),
                    AnalyticsEvent(
                        event_type="page_view",
                        entity_type="home",
                        entity_id="/",
                        visitor_hash="hash123",
                    ),
                ]
            )
            db.commit()
            draft_paper_id = draft_paper.id
            pub_paper_id = pub_paper.id

        # Create disposable restricted roles (NOSUPERUSER NOBYPASSRLS) and non-super backend role
        with test_engine.begin() as conn:
            conn.execute(
                text(f"CREATE ROLE {anon_role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS")
            )
            conn.execute(
                text(f"CREATE ROLE {auth_role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS")
            )
            conn.execute(
                text(f"CREATE ROLE {backend_role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS")
            )
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {backend_role}"))
            conn.execute(
                text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {backend_role}")
            )
            conn.execute(
                text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {backend_role}")
            )

        # 1. Restricted anon role is denied at table-grant layer on sensitive & public tables
        for tbl in (
            "admin_users",
            "analytics_events",
            "question_papers",
            "extracted_questions",
            "syllabus_versions",
            "document_page_extractions",
            "ai_generated_answers",
            "branches",
        ):
            with test_engine.begin() as conn:
                conn.execute(text(f"SET LOCAL ROLE {anon_role}"))
                with pytest.raises(ProgrammingError):
                    conn.execute(text(f"SELECT count(*) FROM public.{tbl}")).scalar()

        # 2. Defense-in-depth: even if USAGE + SELECT/INSERT/UPDATE/DELETE grants were accidentally
        # restored to authenticated role, RLS default-deny blocks all reads (0 rows) and all writes!
        with test_engine.begin() as conn:
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {auth_role}"))
            conn.execute(
                text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {auth_role}")
            )
            conn.execute(text(f"SET LOCAL ROLE {auth_role}"))
            assert conn.execute(text("SELECT id, email, password_hash FROM public.admin_users")).all() == []
            assert conn.execute(text("SELECT id FROM public.question_papers")).all() == []
            assert conn.execute(text("SELECT id FROM public.extracted_questions")).all() == []
            assert conn.execute(text("SELECT id FROM public.analytics_events")).all() == []
            with pytest.raises(ProgrammingError):
                conn.execute(
                    text(
                        "INSERT INTO public.analytics_events (id, event_type, created_at) "
                        "VALUES ('00000000-0000-0000-0000-000000000001', 'page_view', NOW())"
                    )
                )

        # 3. Non-superuser backend role (like FastAPI DB role) retains full CRUD & sequence inserts
        with test_engine.begin() as conn:
            conn.execute(text(f"SET LOCAL ROLE {backend_role}"))
            assert conn.execute(text("SELECT count(*) FROM public.admin_users")).scalar() == 1
            assert conn.execute(text("SELECT count(*) FROM public.question_papers")).scalar() == 2
            conn.execute(
                text(
                    "INSERT INTO public.branches (code, name, created_at) "
                    "VALUES ('TESTB', 'Test Branch', NOW())"
                )
            )
            assert (
                conn.execute(
                    text("SELECT name FROM public.branches WHERE code = 'TESTB'")
                ).scalar()
                == "Test Branch"
            )

        # 4. FastAPI public & admin HTTP behavior remains preserved under RLS-locked DB
        pub_list = client.get("/api/papers")
        assert pub_list.status_code == 200
        assert [p["id"] for p in pub_list.json()] == [str(pub_paper_id)]

        draft_resp = client.get(f"/api/papers/{draft_paper_id}")
        assert draft_resp.status_code == 404

        draft_qs = client.get(f"/api/papers/{draft_paper_id}/questions")
        assert draft_qs.status_code == 404

        search_pub = client.get("/api/questions/search?q=Published")
        assert search_pub.status_code == 200
        assert len(search_pub.json()) == 1

        search_draft = client.get("/api/questions/search?q=Secret")
        assert search_draft.status_code == 200
        assert search_draft.json() == []

        login = client.post(
            "/api/admin/auth/login",
            json={"email": "rls-admin@example.com", "password": "StrongAdminPass99!"},
        )
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert len(client.get("/api/admin/papers", headers=headers).json()) == 2
    finally:
        with test_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT ALL ON SCHEMA public TO PUBLIC;"))
            for r in (anon_role, auth_role, backend_role):
                conn.execute(text(f"DROP ROLE IF EXISTS {r}"))
