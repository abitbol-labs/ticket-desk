"""add environment to tickets

Revision ID: f72c8e90d1ac
Revises: ed7e02d1108c
Create Date: 2026-11-28 09:24:39.677816

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f72c8e90d1ac"
down_revision: str | Sequence[str] | None = "ed7e02d1108c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

environment_enum = sa.Enum(
    "local",
    "development",
    "staging",
    "production",
    name="ticket_environment",
)


def upgrade() -> None:
    """Upgrade schema."""
    environment_enum.create(op.get_bind(), checkfirst=False)

    op.add_column(
        "tickets",
        sa.Column("environment", environment_enum, nullable=True),
    )

    op.execute("UPDATE tickets SET environment = 'local' WHERE environment IS NULL")

    op.alter_column("tickets", "environment", nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tickets", "environment")
    environment_enum.drop(op.get_bind(), checkfirst=False)
