"""add_topic_hierarchy_and_primary_mapping

Revision ID: b2c3d4e5f6a1
Revises: 0a9a8bcf249f
Create Date: 2026-12-15 03:18:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a1"
down_revision: Union[str, Sequence[str], None] = "0a9a8bcf249f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "syllabus_topic_nodes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("syllabus_topic_id", sa.Uuid(), nullable=False),
        sa.Column("parent_node_id", sa.Uuid(), nullable=True),
        sa.Column("node_type", sa.String(length=16), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_node_id"],
            ["syllabus_topic_nodes.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["syllabus_topic_id"],
            ["syllabus_topics.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_syllabus_topic_nodes_syllabus_topic_id",
        "syllabus_topic_nodes",
        ["syllabus_topic_id"],
        unique=False,
    )
    op.create_index(
        "ix_syllabus_topic_nodes_parent_node_id",
        "syllabus_topic_nodes",
        ["parent_node_id"],
        unique=False,
    )

    op.add_column(
        "question_topic_mappings",
        sa.Column("syllabus_node_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "question_topic_mappings",
        sa.Column(
            "is_primary",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_foreign_key(
        "fk_qtm_syllabus_node_id",
        "question_topic_mappings",
        "syllabus_topic_nodes",
        ["syllabus_node_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_question_topic_mappings_syllabus_node_id",
        "question_topic_mappings",
        ["syllabus_node_id"],
        unique=False,
    )
    op.create_index(
        "ix_qtm_topic_review",
        "question_topic_mappings",
        ["syllabus_topic_id", "needs_review"],
        unique=False,
    )
    op.create_index(
        "uq_primary_mapping_per_question",
        "question_topic_mappings",
        ["extracted_question_id"],
        unique=True,
        postgresql_where=sa.text("is_primary IS TRUE"),
    )

    op.create_index(
        "ix_syllabus_versions_subject_id",
        "syllabus_versions",
        ["subject_id"],
        unique=False,
    )
    op.create_index(
        "ix_syllabus_topics_syllabus_version_id",
        "syllabus_topics",
        ["syllabus_version_id"],
        unique=False,
    )
    op.create_index(
        "ix_question_papers_subject_id",
        "question_papers",
        ["subject_id"],
        unique=False,
    )
    op.create_index(
        "ix_question_similarity_links_target_question_id",
        "question_similarity_links",
        ["target_question_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_question_similarity_links_target_question_id", table_name="question_similarity_links")
    op.drop_index("ix_question_papers_subject_id", table_name="question_papers")
    op.drop_index("ix_syllabus_topics_syllabus_version_id", table_name="syllabus_topics")
    op.drop_index("ix_syllabus_versions_subject_id", table_name="syllabus_versions")

    op.drop_index("uq_primary_mapping_per_question", table_name="question_topic_mappings")
    op.drop_index("ix_qtm_topic_review", table_name="question_topic_mappings")
    op.drop_index("ix_question_topic_mappings_syllabus_node_id", table_name="question_topic_mappings")
    op.drop_constraint("fk_qtm_syllabus_node_id", "question_topic_mappings", type_="foreignkey")
    op.drop_column("question_topic_mappings", "is_primary")
    op.drop_column("question_topic_mappings", "syllabus_node_id")

    op.drop_index("ix_syllabus_topic_nodes_parent_node_id", table_name="syllabus_topic_nodes")
    op.drop_index("ix_syllabus_topic_nodes_syllabus_topic_id", table_name="syllabus_topic_nodes")
    op.drop_table("syllabus_topic_nodes")
