"""provider probe persistence

Revision ID: 0007_provider_probes
Revises: 0006_settings_backup
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_provider_probes"
down_revision: str | None = "0006_settings_backup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "provider_probe_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider_type", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("configured", sa.Boolean(), nullable=False),
        sa.Column("degraded", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("error_category", sa.String(length=32), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("safe_message", sa.Text(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_provider_probe_records_provider_type", "provider_probe_records", ["provider_type"])
    op.create_index("ix_provider_probe_records_state", "provider_probe_records", ["state"])
    op.create_index("ix_provider_probe_records_checked_at", "provider_probe_records", ["checked_at"])


def downgrade() -> None:
    op.drop_index("ix_provider_probe_records_checked_at", table_name="provider_probe_records")
    op.drop_index("ix_provider_probe_records_state", table_name="provider_probe_records")
    op.drop_index("ix_provider_probe_records_provider_type", table_name="provider_probe_records")
    op.drop_table("provider_probe_records")
