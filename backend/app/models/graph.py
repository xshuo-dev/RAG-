"""Optional Graph RAG relational storage for entities, edges, and provenance."""
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GraphEntity(Base):
    __tablename__ = "graph_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(64), default="concept", nullable=False)
    canonical_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    document_version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id"), index=True, nullable=False
    )
    kb_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "canonical_hash",
            "document_version_id",
            name="uq_graph_entity_version",
        ),
    )


class GraphRelation(Base):
    __tablename__ = "graph_relations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_entity_id: Mapped[int] = mapped_column(
        ForeignKey("graph_entities.id"), index=True, nullable=False
    )
    target_entity_id: Mapped[int] = mapped_column(
        ForeignKey("graph_entities.id"), index=True, nullable=False
    )
    relation: Mapped[str] = mapped_column(String(128), nullable=False)
    canonical_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    document_version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id"), index=True, nullable=False
    )
    kb_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "canonical_hash",
            "document_version_id",
            name="uq_graph_relation_version",
        ),
    )


class GraphEntityChunk(Base):
    """Association between a graph entity and the chunk that evidenced it."""

    __tablename__ = "graph_entity_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[int] = mapped_column(
        ForeignKey("graph_entities.id"), index=True, nullable=False
    )
    chunk_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    document_version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id"), index=True, nullable=False
    )
    kb_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "entity_id",
            "chunk_id",
            name="uq_graph_entity_chunk",
        ),
    )
