"""Initial MEDFICHA development foundation.

Revision ID: 20261222_0001
Revises:
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261222_0001"
down_revision = None
branch_labels = None
depends_on = None

json_document = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "clinics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("timezone_name", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_clinics"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_table(
        "clinic_memberships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role IN ('owner', 'admin', 'attendant', 'professional')",
            name="ck_clinic_memberships_membership_role",
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_clinic_memberships"),
        sa.UniqueConstraint("clinic_id", "user_id", name="uq_membership_clinic_user"),
    )
    op.create_index(
        "ix_membership_user_clinic", "clinic_memberships", ["user_id", "clinic_id"], unique=False
    )
    op.create_table(
        "clients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("cpf", sa.String(14), nullable=True),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("observations", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_clients"),
        sa.UniqueConstraint("clinic_id", "id", name="uq_clients_clinic_id"),
        sa.UniqueConstraint("clinic_id", "cpf", name="uq_clients_clinic_cpf"),
    )
    op.create_index("ix_clients_clinic_name", "clients", ["clinic_id", "full_name"], unique=False)
    op.create_table(
        "professionals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("specialty", sa.String(120), nullable=True),
        sa.Column("registration", sa.String(64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["clinic_id", "user_id"],
            ["clinic_memberships.clinic_id", "clinic_memberships.user_id"],
            name="fk_professionals_clinic_user_membership",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_professionals"),
        sa.UniqueConstraint("clinic_id", "id", name="uq_professionals_clinic_id"),
    )
    op.create_index(
        "ix_professionals_clinic_name", "professionals", ["clinic_id", "full_name"], unique=False
    )
    op.create_table(
        "work_days",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("professional_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("work_start", sa.Time(), nullable=False),
        sa.Column("work_end", sa.Time(), nullable=False),
        sa.Column("break_start", sa.Time(), nullable=True),
        sa.Column("break_end", sa.Time(), nullable=True),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_work_days_weekday_range"),
        sa.CheckConstraint("work_start < work_end", name="ck_work_days_work_time_order"),
        sa.CheckConstraint(
            "break_start IS NULL OR break_end IS NULL OR break_start < break_end",
            name="ck_work_days_break_time_order",
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["clinic_id", "professional_id"],
            ["professionals.clinic_id", "professionals.id"],
            name="fk_work_days_clinic_professional",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_work_days"),
        sa.UniqueConstraint("professional_id", "weekday", name="uq_work_days_professional_weekday"),
    )
    op.create_table(
        "questionnaire_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("schema_json", json_document, nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_questionnaire_versions_version_positive"),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_questionnaire_versions"),
        sa.UniqueConstraint("clinic_id", "id", name="uq_questionnaire_clinic_id"),
        sa.UniqueConstraint("clinic_id", "version", name="uq_questionnaire_clinic_version"),
    )
    op.create_table(
        "anamneses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("questionnaire_version_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("answers_json", json_document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'sent', 'in_progress', 'confirmed', 'revoked')",
            name="ck_anamneses_anamnesis_status",
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["clinic_id", "client_id"],
            ["clients.clinic_id", "clients.id"],
            name="fk_anamneses_clinic_client",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["clinic_id", "questionnaire_version_id"],
            ["questionnaire_versions.clinic_id", "questionnaire_versions.id"],
            name="fk_anamneses_clinic_questionnaire",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_anamneses"),
        sa.UniqueConstraint("clinic_id", "id", name="uq_anamneses_clinic_id"),
    )
    op.create_index(
        "ix_anamneses_clinic_client", "anamneses", ["clinic_id", "client_id"], unique=False
    )
    op.create_table(
        "public_intake_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("anamnesis_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["clinic_id", "anamnesis_id"],
            ["anamneses.clinic_id", "anamneses.id"],
            name="fk_public_tokens_clinic_anamnesis",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_public_intake_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_public_intake_tokens_token_hash"),
    )
    op.create_index(
        "ix_public_intake_tokens_clinic",
        "public_intake_tokens",
        ["clinic_id", "expires_at"],
        unique=False,
    )
    op.create_table(
        "appointments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("professional_id", sa.Uuid(), nullable=False),
        sa.Column("appointment_type", sa.String(40), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("starts_at < ends_at", name="ck_appointments_appointment_time_order"),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled')",
            name="ck_appointments_appointment_status",
        ),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["clinic_id", "client_id"],
            ["clients.clinic_id", "clients.id"],
            name="fk_appointments_clinic_client",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["clinic_id", "professional_id"],
            ["professionals.clinic_id", "professionals.id"],
            name="fk_appointments_clinic_professional",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_appointments"),
    )
    op.create_index(
        "ix_appointments_clinic_start", "appointments", ["clinic_id", "starts_at"], unique=False
    )
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            ALTER TABLE appointments
            ADD CONSTRAINT excl_appointments_professional_no_overlap
            EXCLUDE USING gist (
                clinic_id WITH =,
                professional_id WITH =,
                tstzrange(starts_at, ends_at, '[)') WITH &&
            )
            WHERE (status IN ('pending', 'confirmed'))
            """
        )
        op.execute(
            """
            ALTER TABLE appointments
            ADD CONSTRAINT excl_appointments_client_no_overlap
            EXCLUDE USING gist (
                clinic_id WITH =,
                client_id WITH =,
                tstzrange(starts_at, ends_at, '[)') WITH &&
            )
            WHERE (status IN ('pending', 'confirmed'))
            """
        )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("object_type", sa.String(80), nullable=True),
        sa.Column("object_id", sa.String(64), nullable=True),
        sa.Column("details", json_document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_events"),
    )
    op.create_index(
        "ix_audit_clinic_created", "audit_events", ["clinic_id", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_audit_clinic_created", table_name="audit_events")
    op.drop_table("audit_events")
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE appointments DROP CONSTRAINT IF EXISTS "
            "excl_appointments_professional_no_overlap, "
            "DROP CONSTRAINT IF EXISTS excl_appointments_client_no_overlap"
        )
    op.drop_index("ix_appointments_clinic_start", table_name="appointments")
    op.drop_table("appointments")
    op.drop_index("ix_public_intake_tokens_clinic", table_name="public_intake_tokens")
    op.drop_table("public_intake_tokens")
    op.drop_index("ix_anamneses_clinic_client", table_name="anamneses")
    op.drop_table("anamneses")
    op.drop_table("questionnaire_versions")
    op.drop_table("work_days")
    op.drop_index("ix_professionals_clinic_name", table_name="professionals")
    op.drop_table("professionals")
    op.drop_index("ix_clients_clinic_name", table_name="clients")
    op.drop_table("clients")
    op.drop_index("ix_membership_user_clinic", table_name="clinic_memberships")
    op.drop_table("clinic_memberships")
    op.drop_table("auth_sessions")
    op.drop_table("users")
    op.drop_table("clinics")
