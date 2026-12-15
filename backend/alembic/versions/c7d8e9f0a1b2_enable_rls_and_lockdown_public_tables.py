"""enable_rls_and_lockdown_public_tables

Revision ID: c7d8e9f0a1b2
Revises: b2c3d4e5f6a1
Create Date: 2026-12-16 02:45:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ALL_PUBLIC_TABLES: tuple[str, ...] = (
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
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # 1. Enable Row Level Security (default-deny with zero permissive anon/authenticated policies)
    # and revoke table privileges from PUBLIC and Supabase PostgREST roles if they exist.
    for table_name in ALL_PUBLIC_TABLES:
        op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM PUBLIC;")

    op.execute(
        """
        DO $$
        DECLARE
            tbl text;
            target_tables text[] := ARRAY[
                'admin_users',
                'ai_generated_answers',
                'alembic_version',
                'analytics_events',
                'answer_variants',
                'branches',
                'document_page_extractions',
                'extracted_questions',
                'question_papers',
                'question_similarity_links',
                'question_topic_mappings',
                'semesters',
                'subject_offerings',
                'subjects',
                'syllabus_topic_nodes',
                'syllabus_topics',
                'syllabus_versions'
            ];
        BEGIN
            FOREACH tbl IN ARRAY target_tables LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', tbl);
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM authenticated', tbl);
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                    EXECUTE format(
                        'DROP POLICY IF EXISTS service_role_backend_all ON public.%I',
                        tbl
                    );
                    EXECUTE format(
                        'CREATE POLICY service_role_backend_all ON public.%I FOR ALL TO service_role USING (true) WITH CHECK (true)',
                        tbl
                    );
                END IF;
            END LOOP;
        END $$;
        """
    )

    # 2. Revoke sequence access from PUBLIC / anon / authenticated and tighten future defaults
    # for Supabase PostgREST roles while leaving the table/schema owner and backend role intact.
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon';
                EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon';
                EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM authenticated';
                EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM authenticated';
                EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM authenticated';
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Reverse RLS policies & flags cleanly without re-granting PostgREST privileges to anon/authenticated.
    op.execute(
        """
        DO $$
        DECLARE
            tbl text;
            target_tables text[] := ARRAY[
                'admin_users',
                'ai_generated_answers',
                'alembic_version',
                'analytics_events',
                'answer_variants',
                'branches',
                'document_page_extractions',
                'extracted_questions',
                'question_papers',
                'question_similarity_links',
                'question_topic_mappings',
                'semesters',
                'subject_offerings',
                'subjects',
                'syllabus_topic_nodes',
                'syllabus_topics',
                'syllabus_versions'
            ];
        BEGIN
            FOREACH tbl IN ARRAY target_tables LOOP
                EXECUTE format(
                    'DROP POLICY IF EXISTS service_role_backend_all ON public.%I',
                    tbl
                );
                EXECUTE format(
                    'ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY',
                    tbl
                );
            END LOOP;
        END $$;
        """
    )
