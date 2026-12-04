"""Create verifier key/task tables if absent and add nullable key expiry.

Revision ID: 20261204_verifier_key_expiry
Revises: 20260926_relax_owner_app
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "20261204_verifier_key_expiry"
down_revision = "20261115_motivation_retype"
branch_labels = None
depends_on = None


def _has_table(inspector, name):
    return name in inspector.get_table_names()


def _has_column(inspector, table, column):
    return any(col["name"] == column for col in inspector.get_columns(table))


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _has_table(inspector, "verifier_api_keys"):
        op.create_table(
            "verifier_api_keys",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("label", sa.String(120), nullable=False),
            sa.Column("key_hash", sa.String(64), nullable=False),
            sa.Column("scopes", sa.String(255), nullable=False),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index(
            "ix_verifier_api_keys_key_hash",
            "verifier_api_keys",
            ["key_hash"],
            unique=True,
        )
        op.create_index(
            "ix_verifier_api_keys_organization_id",
            "verifier_api_keys",
            ["organization_id"],
        )
    else:
        inspector = sa.inspect(bind)
        if not _has_column(inspector, "verifier_api_keys", "expires_at"):
            op.add_column(
                "verifier_api_keys",
                sa.Column("expires_at", sa.DateTime(), nullable=True),
            )

    if not _has_table(inspector, "requirement_tasks"):
        op.create_table(
            "requirement_tasks",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "requirement_element_id",
                sa.Integer(),
                sa.ForeignKey("archimate_elements.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("holder", sa.String(120), nullable=False),
            sa.Column("status", sa.String(40), nullable=False),
            sa.Column("claimed_at", sa.DateTime(), nullable=True),
            sa.Column("delivered_at", sa.DateTime(), nullable=True),
            sa.Column("commit", sa.String(64), nullable=True),
            sa.Column("files", sa.JSON(), nullable=True),
            sa.Column("test", sa.Text(), nullable=True),
            sa.Column("command", sa.Text(), nullable=True),
            sa.Column("result_line", sa.Text(), nullable=True),
            sa.Column("unmet_parts", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index(
            "ix_requirement_tasks_requirement_element_id",
            "requirement_tasks",
            ["requirement_element_id"],
        )
        op.create_index(
            "ix_requirement_tasks_organization_id",
            "requirement_tasks",
            ["organization_id"],
        )

    if not _has_table(inspector, "verdicts"):
        op.create_table(
            "verdicts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "requirement_element_id",
                sa.Integer(),
                sa.ForeignKey("archimate_elements.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("served_commit", sa.String(64), nullable=False),
            sa.Column("command", sa.Text(), nullable=True),
            sa.Column("result_line", sa.Text(), nullable=True),
            sa.Column("unmet_parts", sa.JSON(), nullable=True),
            sa.Column("recorded_by", sa.String(120), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index(
            "ix_verdicts_requirement_element_id",
            "verdicts",
            ["requirement_element_id"],
        )
        op.create_index(
            "ix_verdicts_served_commit",
            "verdicts",
            ["served_commit"],
        )
        op.create_index(
            "ix_verdicts_organization_id",
            "verdicts",
            ["organization_id"],
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if _has_table(inspector, "verifier_api_keys") and _has_column(
        inspector, "verifier_api_keys", "expires_at"
    ):
        op.drop_column("verifier_api_keys", "expires_at")

    if _has_table(inspector, "verdicts"):
        op.drop_table("verdicts")
    if _has_table(inspector, "requirement_tasks"):
        op.drop_table("requirement_tasks")
    if _has_table(inspector, "verifier_api_keys"):
        op.drop_table("verifier_api_keys")
