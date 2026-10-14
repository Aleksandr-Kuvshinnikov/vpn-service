"""replace remnawave_uuid with remnawave_id

Revision ID: 3ecf699bad05
Revises: c78b635bc65c
Create Date: 2026-10-13 20:17:28.570111

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3ecf699bad05"
down_revision: str | Sequence[str] | None = "c78b635bc65c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("remnawave_id", sa.Integer(), nullable=True))
    op.drop_constraint(op.f("users_remnawave_uuid_key"), "users", type_="unique")
    op.create_unique_constraint("users_remnawave_id_key", "users", ["remnawave_id"])
    op.drop_column("users", "remnawave_uuid")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "users", sa.Column("remnawave_uuid", sa.UUID(), autoincrement=False, nullable=True)
    )
    op.drop_constraint("users_remnawave_id_key", "users", type_="unique")
    op.create_unique_constraint(
        op.f("users_remnawave_uuid_key"),
        "users",
        ["remnawave_uuid"],
        postgresql_nulls_not_distinct=False,
    )
    op.drop_column("users", "remnawave_id")
