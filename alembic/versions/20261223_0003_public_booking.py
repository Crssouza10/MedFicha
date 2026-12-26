"""Add opt-in public clinic booking and one-time client booking tokens.

Revision ID: 20261223_0003
Revises: 20261222_0002
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "20261223_0003"
down_revision = "20261222_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "clinics",
        sa.Column("public_booking_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("clinics", "public_booking_enabled", server_default=None)
    op.create_table(
        "public_booking_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["clinic_id"],
            ["clinics.id"],
            name="fk_public_booking_tokens_clinic_id_clinics",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["clinic_id", "client_id"],
            ["clients.clinic_id", "clients.id"],
            name="fk_public_booking_tokens_clinic_client",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_public_booking_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_public_booking_tokens_token_hash"),
    )
    op.create_index(
        "ix_public_booking_tokens_clinic_expiry",
        "public_booking_tokens",
        ["clinic_id", "expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_public_booking_tokens_clinic_expiry", table_name="public_booking_tokens")
    op.drop_table("public_booking_tokens")
    op.drop_column("clinics", "public_booking_enabled")
