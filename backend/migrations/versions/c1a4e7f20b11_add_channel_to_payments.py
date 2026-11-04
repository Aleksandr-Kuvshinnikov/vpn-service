"""add channel to payments

Revision ID: c1a4e7f20b11
Revises: 5b1c7d9e2a40
Create Date: 2026-11-04 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1a4e7f20b11"
down_revision: str | Sequence[str] | None = "5b1c7d9e2a40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: все существующие платежи пришли из бота."""
    op.add_column(
        "payments",
        sa.Column("channel", sa.String(), server_default="bot", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("payments", "channel")
