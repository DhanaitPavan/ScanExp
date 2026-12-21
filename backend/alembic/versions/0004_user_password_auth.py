"""Add password_hash column to users for registered accounts.

Revision ID: 0004_user_password_auth
Revises: 0003_scientific_retrieval
Create Date: 2026-12-21 17:35:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0004_user_password_auth"
down_revision: str | None = "0003_scientific_retrieval"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "password_hash")
