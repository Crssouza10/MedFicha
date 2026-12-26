"""Add client gender and active state for operational records.

Revision ID: 20261222_0002
Revises: 20261222_0001
Create Date: 2026-12-22
"""

import sqlalchemy as sa

from alembic import op

revision = "20261222_0002"
down_revision = "20261222_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("gender", sa.String(length=40), nullable=True))
    op.add_column(
        "clients",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.alter_column("clients", "is_active", server_default=None)


def downgrade() -> None:
    op.drop_column("clients", "is_active")
    op.drop_column("clients", "gender")
