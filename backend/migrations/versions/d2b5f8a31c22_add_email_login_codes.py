"""add email login codes and auth events

Revision ID: d2b5f8a31c22
Revises: c1a4e7f20b11
Create Date: 2026-11-04 12:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d2b5f8a31c22"
down_revision: str | Sequence[str] | None = "c1a4e7f20b11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "email_login_codes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_email_login_codes_email"), "email_login_codes", ["email"])
    op.create_table(
        "email_auth_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("ip", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "email_auth_events_kind_email_idx",
        "email_auth_events",
        ["kind", "email", "created_at"],
    )
    op.create_index(
        "email_auth_events_kind_ip_idx", "email_auth_events", ["kind", "ip", "created_at"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("email_auth_events_kind_ip_idx", table_name="email_auth_events")
    op.drop_index("email_auth_events_kind_email_idx", table_name="email_auth_events")
    op.drop_table("email_auth_events")
    op.drop_index(op.f("ix_email_login_codes_email"), table_name="email_login_codes")
    op.drop_table("email_login_codes")
