from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class CorpusSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "corpus_snapshots"

    snapshot_key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sources_manifest: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)


class CanonicalIngredient(TimestampMixin, Base):
    __tablename__ = "canonical_ingredients"

    canonical_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    synonyms: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    identifiers: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    functions: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    categories: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_summary: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    health_claims: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    data_gaps: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)

    chunks: Mapped[list["EvidenceChunk"]] = relationship(
        back_populates="ingredient",
        cascade="all, delete-orphan",
    )


class EvidenceChunk(TimestampMixin, Base):
    __tablename__ = "evidence_chunks"

    citation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    snapshot_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("corpus_snapshots.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    ingredient_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("canonical_ingredients.canonical_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    source_id: Mapped[str] = mapped_column(String(64), default="", index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(32), default="scientific_research", index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    identifier: Mapped[str] = mapped_column(String(255), nullable=False)
    published_date: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    study_type: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    evidence_grade: Mapped[str] = mapped_column(String(32), default="insufficient", nullable=False)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    query_terms: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)

    ingredient: Mapped[CanonicalIngredient | None] = relationship(back_populates="chunks")
