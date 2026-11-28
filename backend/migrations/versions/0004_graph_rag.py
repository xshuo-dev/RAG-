"""Add optional Graph RAG relational storage.

Revision ID: 0004_graph_rag
Revises: 0003_observability
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_graph_rag"
down_revision: str | None = "0003_observability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "graph_entities",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False, server_default="concept"),
        sa.Column("canonical_hash", sa.String(length=64), nullable=False),
        sa.Column("document_version_id", sa.Integer(), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("kb_id", sa.Integer(), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("canonical_hash", "document_version_id", name="uq_graph_entity_version"),
    )
    op.create_index("ix_graph_entities_canonical_hash", "graph_entities", ["canonical_hash"])
    op.create_index("ix_graph_entities_document_version_id", "graph_entities", ["document_version_id"])
    op.create_index("ix_graph_entities_kb_id", "graph_entities", ["kb_id"])

    op.create_table(
        "graph_relations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_entity_id", sa.Integer(), sa.ForeignKey("graph_entities.id"), nullable=False),
        sa.Column("target_entity_id", sa.Integer(), sa.ForeignKey("graph_entities.id"), nullable=False),
        sa.Column("relation", sa.String(length=128), nullable=False),
        sa.Column("canonical_hash", sa.String(length=64), nullable=False),
        sa.Column("document_version_id", sa.Integer(), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("kb_id", sa.Integer(), nullable=False),
        sa.Column("evidence_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("canonical_hash", "document_version_id", name="uq_graph_relation_version"),
    )
    op.create_index("ix_graph_relations_canonical_hash", "graph_relations", ["canonical_hash"])
    op.create_index("ix_graph_relations_document_version_id", "graph_relations", ["document_version_id"])
    op.create_index("ix_graph_relations_kb_id", "graph_relations", ["kb_id"])
    op.create_index("ix_graph_relations_source_entity_id", "graph_relations", ["source_entity_id"])
    op.create_index("ix_graph_relations_target_entity_id", "graph_relations", ["target_entity_id"])

    op.create_table(
        "graph_entity_chunks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("entity_id", sa.Integer(), sa.ForeignKey("graph_entities.id"), nullable=False),
        sa.Column("chunk_id", sa.String(length=64), nullable=False),
        sa.Column("document_version_id", sa.Integer(), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("kb_id", sa.Integer(), nullable=False),
        sa.Column("evidence_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("entity_id", "chunk_id", name="uq_graph_entity_chunk"),
    )
    op.create_index("ix_graph_entity_chunks_entity_id", "graph_entity_chunks", ["entity_id"])
    op.create_index("ix_graph_entity_chunks_chunk_id", "graph_entity_chunks", ["chunk_id"])
    op.create_index("ix_graph_entity_chunks_document_version_id", "graph_entity_chunks", ["document_version_id"])
    op.create_index("ix_graph_entity_chunks_kb_id", "graph_entity_chunks", ["kb_id"])


def downgrade() -> None:
    op.drop_index("ix_graph_relations_target_entity_id", table_name="graph_relations")
    op.drop_index("ix_graph_relations_source_entity_id", table_name="graph_relations")
    op.drop_index("ix_graph_relations_kb_id", table_name="graph_relations")
    op.drop_index("ix_graph_relations_document_version_id", table_name="graph_relations")
    op.drop_index("ix_graph_relations_canonical_hash", table_name="graph_relations")
    op.drop_table("graph_relations")
    op.drop_index("ix_graph_entity_chunks_kb_id", table_name="graph_entity_chunks")
    op.drop_index("ix_graph_entity_chunks_document_version_id", table_name="graph_entity_chunks")
    op.drop_index("ix_graph_entity_chunks_chunk_id", table_name="graph_entity_chunks")
    op.drop_index("ix_graph_entity_chunks_entity_id", table_name="graph_entity_chunks")
    op.drop_table("graph_entity_chunks")
    op.drop_index("ix_graph_entities_kb_id", table_name="graph_entities")
    op.drop_index("ix_graph_entities_document_version_id", table_name="graph_entities")
    op.drop_index("ix_graph_entities_canonical_hash", table_name="graph_entities")
    op.drop_table("graph_entities")
