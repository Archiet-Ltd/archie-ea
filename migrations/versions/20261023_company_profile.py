"""Seller-side company profile tables, fenced by organisation (Entelim Company Brain, Slice 1).

Expand step only: adds four new tables. Nothing existing is read differently,
altered or dropped. Idempotent: each table and index is created only when
absent, so a second run (or a database where ``init-db`` got there first) is a
no-op. The same revision fences the four tables with row-level security, using
the policy text of the earlier fencing revisions.

Revision ID: 20261023_company_profile
Revises: 20261022_erole_no_default
Create Date: 2026-10-23
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect, text

revision = "20261023_company_profile"
down_revision = "20261022_erole_no_default"
branch_labels = None
depends_on = None


_ORG = "NULLIF(current_setting('archie.organization_id', true), '')::integer"
_PLATFORM = "COALESCE(current_setting('archie.platform_scope', true), '') = 'on'"
_TENANT_RULE = f"organization_id = {_ORG} OR {_PLATFORM}"

TENANT_POLICIES = ("tenant_select", "tenant_insert", "tenant_update", "tenant_delete")
_TENANT_DEFINITIONS = (
    ("SELECT", _TENANT_RULE, None),
    ("INSERT", None, _TENANT_RULE),
    ("UPDATE", _TENANT_RULE, _TENANT_RULE),
    ("DELETE", _TENANT_RULE, None),
)

TENANT_TABLES = (
    "company_legal_entities",
    "company_profile_facts",
    "company_insurance_covers",
    "company_profile_audit_log",
)
HYBRID_TABLES = ()


def _org_column():
    return sa.Column(
        "organization_id", sa.Integer(),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False,
    )


def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)

    if not inspector.has_table("company_legal_entities"):
        op.create_table(
            "company_legal_entities",
            sa.Column("id", sa.Integer(), primary_key=True),
            _org_column(),
            sa.Column("legal_name", sa.String(255), nullable=False),
            sa.Column("jurisdiction", sa.String(64)),
            sa.Column("registration_number", sa.String(64)),
            sa.Column("stale_after_days", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not inspector.has_table("company_profile_facts"):
        op.create_table(
            "company_profile_facts",
            sa.Column("id", sa.Integer(), primary_key=True),
            _org_column(),
            sa.Column("legal_entity_id", sa.Integer(),
                      sa.ForeignKey("company_legal_entities.id", ondelete="CASCADE"), nullable=False),
            sa.Column("group", sa.String(32), nullable=False),
            sa.Column("key", sa.String(64), nullable=False),
            sa.Column("person_ref", sa.String(128)),
            sa.Column("value", sa.Text()),
            sa.Column("visibility", sa.String(16), nullable=False, server_default="private"),
            sa.Column("source", sa.Text()),
            sa.Column("confirmed_at", sa.DateTime()),
            sa.Column("confirmed_by_user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not inspector.has_table("company_insurance_covers"):
        op.create_table(
            "company_insurance_covers",
            sa.Column("id", sa.Integer(), primary_key=True),
            _org_column(),
            sa.Column("legal_entity_id", sa.Integer(),
                      sa.ForeignKey("company_legal_entities.id", ondelete="CASCADE"), nullable=False),
            sa.Column("cover_type", sa.String(64), nullable=False),
            sa.Column("insurer", sa.String(255), nullable=False),
            sa.Column("policy_number", sa.String(128)),
            sa.Column("indemnity_limit", sa.Numeric(14, 2)),
            sa.Column("currency", sa.String(3), nullable=False, server_default="GBP"),
            sa.Column("start_date", sa.Date()),
            sa.Column("expiry_date", sa.Date()),
            sa.Column("certificate_ref", sa.String(512)),
            sa.Column("visibility", sa.String(16), nullable=False, server_default="private"),
            sa.Column("source", sa.Text()),
            sa.Column("confirmed_at", sa.DateTime()),
            sa.Column("confirmed_by_user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL")),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if not inspector.has_table("company_profile_audit_log"):
        op.create_table(
            "company_profile_audit_log",
            sa.Column("id", sa.Integer(), primary_key=True),
            _org_column(),
            sa.Column("legal_entity_id", sa.Integer(),
                      sa.ForeignKey("company_legal_entities.id", ondelete="SET NULL")),
            sa.Column("subject_type", sa.String(32), nullable=False),
            sa.Column("subject_key", sa.String(128), nullable=False),
            sa.Column("action", sa.String(32), nullable=False),
            sa.Column("actor_kind", sa.String(16), nullable=False),
            sa.Column("actor_user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL")),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("old_value", sa.Text()),
            sa.Column("new_value", sa.Text()),
            sa.Column("person_ref", sa.String(128)),
            sa.Column("is_personal", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    for statement in (
        "CREATE INDEX IF NOT EXISTS ix_company_legal_entities_organization_id "
        "ON company_legal_entities (organization_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_facts_organization_id "
        "ON company_profile_facts (organization_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_facts_legal_entity_id "
        "ON company_profile_facts (legal_entity_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_facts_entity_key "
        "ON company_profile_facts (legal_entity_id, key)",
        "CREATE INDEX IF NOT EXISTS ix_company_insurance_covers_organization_id "
        "ON company_insurance_covers (organization_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_insurance_covers_legal_entity_id "
        "ON company_insurance_covers (legal_entity_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_audit_log_organization_id "
        "ON company_profile_audit_log (organization_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_audit_log_legal_entity_id "
        "ON company_profile_audit_log (legal_entity_id)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_audit_log_occurred_at "
        "ON company_profile_audit_log (occurred_at)",
        "CREATE INDEX IF NOT EXISTS ix_company_profile_audit_log_person_ref "
        "ON company_profile_audit_log (person_ref)",
    ):
        op.execute(statement)

    for table in TENANT_TABLES:
        _fence(bind, table)


def _fence(bind, table: str) -> None:
    may_alter = bind.execute(
        text(
            "SELECT pg_has_role(current_user, c.relowner, 'USAGE') "
            "FROM pg_class c WHERE c.oid = to_regclass(:t)"
        ),
        {"t": f"public.{table}"},
    ).scalar()
    if not may_alter:
        print(f"WARNING row-level security skipped: {table} is not owned by the migration role")
        return
    # Table names are literal module constants; nothing here is user input.
    for name, (command, using, check) in zip(TENANT_POLICIES, _TENANT_DEFINITIONS):
        bind.execute(text(f"DROP POLICY IF EXISTS {name} ON public.{table}"))  # nosec B608 - table names from a literal constant
        clause = ""
        if using is not None:
            clause += f" USING ({using})"
        if check is not None:
            clause += f" WITH CHECK ({check})"
        bind.execute(
            text(f"CREATE POLICY {name} ON public.{table} FOR {command}{clause}")  # nosec B608 - table names from a literal constant
        )
    bind.execute(text(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY"))  # nosec B608 - table names from a literal constant
    print(f"row-level security: fenced {table}")


def downgrade():
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")  # nosec B608 - table names from a literal constant
