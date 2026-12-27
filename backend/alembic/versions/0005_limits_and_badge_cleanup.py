"""Guest scan counter, rate limit table, and removal of false concern badges.

Revision ID: 0005_limits_and_badge_cleanup
Revises: 0004_user_password_auth
Create Date: 2026-12-23 16:30:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_limits_and_badge_cleanup"
down_revision: str | None = "0004_user_password_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("guest_scans_used", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        "UPDATE users SET guest_scans_used = "
        "(SELECT COUNT(*) FROM scans WHERE scans.owner_id = users.id)"
    )

    op.create_table(
        "rate_limit_hits",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("bucket", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_rate_limit_hits"),
    )
    op.create_index(
        "ix_rate_limit_hits_bucket_created_at",
        "rate_limit_hits",
        ["bucket", "created_at"],
    )

    # Chat replies used to stamp "none_found" without retrieving any evidence.
    # A real level only ever comes with a report, so clear the ones without.
    op.execute(
        "UPDATE scans SET overall_concern = NULL "
        "WHERE overall_concern = 'none_found' "
        "AND NOT EXISTS (SELECT 1 FROM reports WHERE reports.scan_id = scans.id)"
    )


def downgrade() -> None:
    # The cleared badges are not restored: they never reflected any finding.
    op.drop_index("ix_rate_limit_hits_bucket_created_at", table_name="rate_limit_hits")
    op.drop_table("rate_limit_hits")
    op.drop_column("users", "guest_scans_used")
