"""persist observability metrics across restarts

Revision ID: 0008_metric_persistence
Revises: 0007_provider_probes
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_metric_persistence"
down_revision: str | None = "0007_provider_probes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SERIES_COLUMNS = [
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("name", sa.String(length=128), nullable=False),
    sa.Column("kind", sa.String(length=16), nullable=False),
    sa.Column("labels_json", sa.Text(), nullable=False, server_default="{}"),
    sa.Column("labels_hash", sa.String(length=64), nullable=False),
    sa.Column("provider", sa.String(length=32), nullable=False, server_default=""),
    sa.Column("model", sa.String(length=128), nullable=False, server_default=""),
    sa.Column("capability", sa.String(length=32), nullable=False, server_default=""),
    sa.Column("status", sa.String(length=32), nullable=False, server_default=""),
    sa.Column("source", sa.String(length=64), nullable=False, server_default=""),
    sa.Column("value", sa.Float(), nullable=True),
    sa.Column("count", sa.Integer(), nullable=True),
    sa.Column("total_sum", sa.Float(), nullable=True),
    sa.Column("buckets_json", sa.Text(), nullable=False, server_default=""),
    sa.Column("updated_at", sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("name", "labels_hash", name="uq_metric_series_name_labels"),
]

_INDEX_COLUMNS = ("name", "labels_hash", "provider", "model", "capability", "status", "source")


def _create_indexes(table: str, timestamp_column: str) -> None:
    for column in _INDEX_COLUMNS:
        op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_index(f"ix_{table}_{timestamp_column}", table, [timestamp_column])


def _drop_indexes(table: str, timestamp_column: str) -> None:
    op.drop_index(f"ix_{table}_{timestamp_column}", table_name=table)
    for column in reversed(_INDEX_COLUMNS):
        op.drop_index(f"ix_{table}_{column}", table_name=table)


def upgrade() -> None:
    op.create_table("metric_series", *_SERIES_COLUMNS)
    _create_indexes("metric_series", "updated_at")

    op.create_table(
        "metric_samples",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("labels_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("labels_hash", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("model", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("capability", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("count", sa.Integer(), nullable=True),
        sa.Column("total_sum", sa.Float(), nullable=True),
        sa.Column("buckets_json", sa.Text(), nullable=False, server_default=""),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    _create_indexes("metric_samples", "captured_at")


def downgrade() -> None:
    _drop_indexes("metric_samples", "captured_at")
    op.drop_table("metric_samples")
    _drop_indexes("metric_series", "updated_at")
    op.drop_table("metric_series")
