"""Store the full personal contact section of the anamnesis.

Revision ID: 20261223_0004
Revises: 20261223_0003
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "20261223_0004"
down_revision = "20261223_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("email", sa.String(length=320), nullable=True))
    op.add_column("clients", sa.Column("address", sa.String(length=240), nullable=True))
    op.add_column("clients", sa.Column("postal_code", sa.String(length=16), nullable=True))
    op.add_column("clients", sa.Column("city", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("clients", "city")
    op.drop_column("clients", "postal_code")
    op.drop_column("clients", "address")
    op.drop_column("clients", "email")
