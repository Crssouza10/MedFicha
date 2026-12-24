"""Add first-login credentials and individual client account bindings.

Revision ID: 20261224_0006
Revises: 20261223_0005
Create Date: 2026-12-24
"""

import sqlalchemy as sa

from alembic import op

revision = "20261224_0006"
down_revision = "20261223_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("must_change_password", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("temporary_password_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "clinic_memberships",
        sa.Column("credential_delivery_status", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "clinic_memberships",
        sa.Column("credential_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "clinic_memberships",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "client_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("credential_delivery_status", sa.String(length=16), nullable=False),
        sa.Column("credential_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "credential_delivery_status IN ('pending', 'sent', 'failed')",
            name="ck_client_accounts_client_account_delivery_status",
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["clinic_id", "client_id"],
            ["clients.clinic_id", "clients.id"],
            name="fk_client_accounts_clinic_client",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_client_accounts"),
        sa.UniqueConstraint("clinic_id", "client_id", name="uq_client_accounts_clinic_client"),
        sa.UniqueConstraint("clinic_id", "user_id", name="uq_client_accounts_clinic_user"),
    )
    op.create_index(
        "ix_client_accounts_user_clinic",
        "client_accounts",
        ["user_id", "clinic_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_client_accounts_user_clinic", table_name="client_accounts")
    op.drop_table("client_accounts")
    op.drop_column("clinic_memberships", "email_verified_at")
    op.drop_column("clinic_memberships", "credential_sent_at")
    op.drop_column("clinic_memberships", "credential_delivery_status")
    op.drop_column("users", "temporary_password_expires_at")
    op.drop_column("users", "must_change_password")
