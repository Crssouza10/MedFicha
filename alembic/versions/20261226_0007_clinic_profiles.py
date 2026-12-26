"""Add the clinic profile and permission catalog.

Revision ID: 20261226_0007
Revises: 20261224_0006
"""

import sqlalchemy as sa

from alembic import op

revision = "20261226_0007"
down_revision = "20261224_0006"
branch_labels = None
depends_on = None

RESOURCES = {
    "clients": ("view", "create", "update", "deactivate"),
    "intake": ("create", "deactivate"),
    "anamneses": ("view",),
    "professionals": ("view", "create", "update", "deactivate"),
    "work_days": ("view", "update"),
    "appointments": ("view", "create", "deactivate"),
    "collaborators": ("view", "create", "update", "deactivate", "administer"),
    "profiles": ("view", "administer"),
    "own_profile": ("view",),
    "own_anamneses": ("view",),
    "own_appointments": ("view",),
    "own_password": ("update",),
}
PROFILES = (
    ("master", "Master", "Acesso completo aos módulos autorizados da própria clínica."),
    ("attendant", "Atendente", "Operação e cadastros da clínica, conforme permissões."),
    ("client", "Usuário/Cliente", "Consulta e gerenciamento da própria conta."),
)


def upgrade() -> None:
    catalog = op.create_table(
        "access_resources",
        sa.Column("resource", sa.String(40), primary_key=True),
        sa.Column("action", sa.String(20), primary_key=True),
    )
    op.bulk_insert(catalog, [
        {"resource": resource, "action": action}
        for resource, actions in RESOURCES.items() for action in actions
    ])
    profiles = op.create_table(
        "clinic_profiles",
        sa.Column("clinic_id", sa.Uuid(), sa.ForeignKey("clinics.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("code", sa.String(24), primary_key=True),
        sa.Column("base_code", sa.String(24), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "(code IN ('master', 'attendant', 'client') AND base_code = code) OR "
            "(code NOT IN ('master', 'attendant', 'client') AND base_code = 'attendant')",
            name="profile_base",
        ),
        sa.CheckConstraint("code != 'master' OR is_active", name="master_active"),
    )
    clinics = sa.table("clinics", sa.column("id", sa.Uuid()))
    for code, name, description in PROFILES:
        op.execute(profiles.insert().from_select(
            ("clinic_id", "code", "base_code", "name", "description", "is_active"),
            sa.select(
                clinics.c.id, sa.literal(code), sa.literal(code), sa.literal(name), sa.literal(description), sa.true(),
            ),
        ))
    op.create_table(
        "clinic_permissions",
        sa.Column("clinic_id", sa.Uuid(), primary_key=True),
        sa.Column("profile_code", sa.String(24), primary_key=True),
        sa.Column("resource", sa.String(40), primary_key=True),
        sa.Column("action", sa.String(20), primary_key=True),
        sa.Column("allowed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["clinic_id", "profile_code"], ["clinic_profiles.clinic_id", "clinic_profiles.code"],
            name="fk_clinic_permissions_profile", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resource", "action"], ["access_resources.resource", "access_resources.action"],
            name="fk_clinic_permissions_resource",
        ),
        sa.CheckConstraint("profile_code != 'master' AND resource != 'own_password'", name="editable_permission"),
    )

    op.add_column("clinic_memberships", sa.Column("profile_code", sa.String(24)))
    op.create_foreign_key(
        "fk_membership_clinic_profile", "clinic_memberships", "clinic_profiles",
        ["clinic_id", "profile_code"], ["clinic_id", "code"],
    )
    op.create_check_constraint(
        "operational_profile", "clinic_memberships", "profile_code IS NULL OR role IN ('attendant', 'professional')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_clinic_memberships_operational_profile"), "clinic_memberships", type_="check")
    op.drop_constraint("fk_membership_clinic_profile", "clinic_memberships", type_="foreignkey")
    op.drop_column("clinic_memberships", "profile_code")
    op.drop_table("clinic_permissions")
    op.drop_table("clinic_profiles")
    op.drop_table("access_resources")
