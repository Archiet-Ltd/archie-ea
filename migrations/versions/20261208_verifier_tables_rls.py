"""Row-level security on verifier tables added after the base fence (R1-B20 PR 3 follow-up).

The tables ``requirement_tasks`` and ``verdicts`` were created in
``20261204_verifier_key_expiry`` after the base row-level security revision
``20261008_row_level_security`` ran. Alembic runs a revision once, so they need
their own fencing revision that lists only these two tables.

This revision copies the approach and helper calls from the base fence exactly.
It is idempotent: every policy is dropped and recreated, so a re-run converges
to exactly these definitions. The migration imports nothing from ``app``.

Revision ID: 20261208_verifier_tables_rls
Revises: 20261204_verifier_key_expiry
Create Date: 2026-12-08
"""
from alembic import op
from sqlalchemy import text

revision = "20261208_verifier_tables_rls"
down_revision = "20261204_verifier_key_expiry"
branch_labels = None
depends_on = None


# The session organisation, built once and used in every policy. NULLIF turns
# the empty string a reused connection reports into NULL before the cast.
_ORG = "NULLIF(current_setting('archie.organization_id', true), '')::integer"
# Sanctioned no-organisation paths (platform_scope) are admitted by every policy.
_PLATFORM = "COALESCE(current_setting('archie.platform_scope', true), '') = 'on'"

_TENANT_RULE = f"organization_id = {_ORG} OR {_PLATFORM}"

TENANT_POLICIES = ("tenant_select", "tenant_insert", "tenant_update", "tenant_delete")

# (command, USING, WITH CHECK) per policy, in the order of the names above.
_TENANT_DEFINITIONS = (
    ("SELECT", _TENANT_RULE, None),
    ("INSERT", None, _TENANT_RULE),
    ("UPDATE", _TENANT_RULE, _TENANT_RULE),
    ("DELETE", _TENANT_RULE, None),
)

# The two tables created in 20261204_verifier_key_expiry that carry TenantMixin
# semantics (every row belongs to exactly one organisation).
TENANT_TABLES = (
    "requirement_tasks",
    "verdicts",
)


def _skip_reason(bind, table: str, *, need_column: bool):
    """Return None when the table can be fenced, else the reason it is skipped."""
    present = bind.execute(
        text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{table}"}
    ).scalar()
    if not present:
        return "absent"
    if need_column:
        has_column = bind.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :t "
                "AND column_name = 'organization_id')"
            ),
            {"t": table},
        ).scalar()
        if not has_column:
            print(f"WARNING row-level security skipped: {table} has no organization_id column")
            return "no organization_id column"
    may_alter = bind.execute(
        text(
            "SELECT pg_has_role(current_user, c.relowner, 'USAGE') "
            "FROM pg_class c WHERE c.oid = to_regclass(:t)"
        ),
        {"t": f"public.{table}"},
    ).scalar()
    if not may_alter:
        print(f"WARNING row-level security skipped: {table} is not owned by the migration role")
        return "not owned by the migration role"
    return None


def _fence(bind, table: str, policies, definitions) -> None:
    # Table names come from the literal constants above and the policy text from
    # the module constants; nothing here is user input.
    for name, (command, using, check) in zip(policies, definitions):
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


def upgrade():
    bind = op.get_bind()
    fenced = 0
    skipped = []

    for table in TENANT_TABLES:
        reason = _skip_reason(bind, table, need_column=True)
        if reason is not None:
            skipped.append(f"{table} ({reason})")
            continue
        _fence(bind, table, TENANT_POLICIES, _TENANT_DEFINITIONS)
        fenced += 1

    print(
        f"row-level security: {fenced} tenant tables fenced; "
        f"skipped: {', '.join(skipped) if skipped else 'none'}"
    )


def downgrade():
    bind = op.get_bind()
    for table in TENANT_TABLES:
        if _skip_reason(bind, table, need_column=False) is not None:
            continue
        for name in TENANT_POLICIES:
            bind.execute(text(f"DROP POLICY IF EXISTS {name} ON public.{table}"))  # nosec B608 - table names from a literal constant
        bind.execute(text(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY"))  # nosec B608 - table names from a literal constant
