"""Approved actions split into per-branch, per-role tasks. New table only, so SQLite and Postgres behave the same."""
from alembic import op
import sqlalchemy as sa

revision = "0024_action_tasks"
down_revision = "0023_issue_owner_approval"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "action_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("issue_id", sa.String(36), nullable=False),
        sa.Column("branch_id", sa.String(100), nullable=False),
        sa.Column("assigned_role", sa.String(20), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("note", sa.Text, nullable=False),
        sa.Column("done_by", sa.String(80), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", sa.String(80), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_action_tasks_tenant_id", "action_tasks", ["tenant_id"])
    op.create_index("ix_action_tasks_issue_id", "action_tasks", ["issue_id"])


def downgrade():
    op.drop_index("ix_action_tasks_issue_id", table_name="action_tasks")
    op.drop_index("ix_action_tasks_tenant_id", table_name="action_tasks")
    op.drop_table("action_tasks")
