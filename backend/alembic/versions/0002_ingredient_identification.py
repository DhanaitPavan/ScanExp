"""Add ingredient identification, role separation, and ambiguity columns.

Revision ID: 0002_ingredient_identification
Revises: 0001_initial_schema
Create Date: 2026-12-19 20:15:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_ingredient_identification"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("parsed_ingredients", sa.Column("source_region_id", sa.String(length=36), nullable=True))
    op.add_column(
        "parsed_ingredients",
        sa.Column("role", sa.String(length=32), nullable=False, server_default="other"),
    )
    op.add_column(
        "parsed_ingredients",
        sa.Column("match_type", sa.String(length=32), nullable=False, server_default="none"),
    )
    op.add_column("parsed_ingredients", sa.Column("matched_term", sa.String(length=255), nullable=True))
    op.add_column("parsed_ingredients", sa.Column("stated_amount", sa.String(length=64), nullable=True))
    op.add_column(
        "parsed_ingredients",
        sa.Column("identifiers", JSON_TYPE, nullable=False, server_default=sa.text("'{}'")),
    )
    op.add_column("parsed_ingredients", sa.Column("ambiguity_reason", sa.Text(), nullable=True))
    op.create_index(op.f("ix_parsed_ingredients_role"), "parsed_ingredients", ["role"])
    op.create_foreign_key(
        op.f("fk_parsed_ingredients_source_region_id_text_regions"),
        "parsed_ingredients",
        "text_regions",
        ["source_region_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_parsed_ingredients_source_region_id_text_regions"),
        "parsed_ingredients",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_parsed_ingredients_role"), table_name="parsed_ingredients")
    op.drop_column("parsed_ingredients", "ambiguity_reason")
    op.drop_column("parsed_ingredients", "identifiers")
    op.drop_column("parsed_ingredients", "stated_amount")
    op.drop_column("parsed_ingredients", "matched_term")
    op.drop_column("parsed_ingredients", "match_type")
    op.drop_column("parsed_ingredients", "role")
    op.drop_column("parsed_ingredients", "source_region_id")
