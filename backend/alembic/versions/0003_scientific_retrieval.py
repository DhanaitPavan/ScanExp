"""Add source_id, source_kind, retrieved_at, expires_at, and query_terms to evidence_chunks.

Revision ID: 0003_scientific_retrieval
Revises: 0002_ingredient_identification
Create Date: 2026-12-19 20:30:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_scientific_retrieval"
down_revision: str | None = "0002_ingredient_identification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column(
        "evidence_chunks",
        sa.Column("source_id", sa.String(length=64), nullable=False, server_default=""),
    )
    op.add_column(
        "evidence_chunks",
        sa.Column("source_kind", sa.String(length=32), nullable=False, server_default="scientific_research"),
    )
    op.add_column(
        "evidence_chunks",
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "evidence_chunks",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "evidence_chunks",
        sa.Column("query_terms", JSON_TYPE, nullable=False, server_default=sa.text("'[]'")),
    )
    op.create_index(op.f("ix_evidence_chunks_source_id"), "evidence_chunks", ["source_id"])
    op.create_index(op.f("ix_evidence_chunks_source_kind"), "evidence_chunks", ["source_kind"])
    op.create_index(op.f("ix_evidence_chunks_expires_at"), "evidence_chunks", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_evidence_chunks_expires_at"), table_name="evidence_chunks")
    op.drop_index(op.f("ix_evidence_chunks_source_kind"), table_name="evidence_chunks")
    op.drop_index(op.f("ix_evidence_chunks_source_id"), table_name="evidence_chunks")
    op.drop_column("evidence_chunks", "query_terms")
    op.drop_column("evidence_chunks", "expires_at")
    op.drop_column("evidence_chunks", "retrieved_at")
    op.drop_column("evidence_chunks", "source_kind")
    op.drop_column("evidence_chunks", "source_id")
