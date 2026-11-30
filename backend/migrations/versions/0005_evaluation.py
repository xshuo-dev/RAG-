"""Add evaluation dataset, sample and task storage.

Revision ID: 0005_evaluation
Revises: 0004_graph_rag
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_evaluation"
down_revision: str | None = "0004_graph_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_datasets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("case_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_evaluation_datasets_id", "evaluation_datasets", ["id"])

    op.create_table(
        "evaluation_samples",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("evaluation_datasets.id"), nullable=False),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="fact"),
        sa.Column("evidence_groups_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("reference_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("should_refuse", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("tags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("dataset_id", "case_id", name="uq_evaluation_sample_case"),
    )
    op.create_index("ix_evaluation_samples_dataset_id", "evaluation_samples", ["dataset_id"])

    op.create_table(
        "evaluation_tasks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("evaluation_datasets.id"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column("top_k", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("rerank_top_n", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=False, server_default=""),
        sa.Column("results_json", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_evaluation_tasks_dataset_id", "evaluation_tasks", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_tasks_dataset_id", table_name="evaluation_tasks")
    op.drop_table("evaluation_tasks")
    op.drop_index("ix_evaluation_samples_dataset_id", table_name="evaluation_samples")
    op.drop_table("evaluation_samples")
    op.drop_index("ix_evaluation_datasets_id", table_name="evaluation_datasets")
    op.drop_table("evaluation_datasets")
