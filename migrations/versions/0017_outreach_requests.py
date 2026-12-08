"""Approval records for any external communication about an action. No send path."""
from alembic import op
import sqlalchemy as sa

revision = "0017_outreach_requests"
down_revision = "0016_tenant_settings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "outreach_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("issue_id", sa.String(36), sa.ForeignKey("issues.id"), nullable=False),
        sa.Column("channel", sa.String(40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("requested_by", sa.String(160), nullable=False),
        sa.Column("decided_by", sa.String(160), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outreach_requests_tenant_id", "outreach_requests", ["tenant_id"])
    op.create_index("ix_outreach_requests_issue_id", "outreach_requests", ["issue_id"])


def downgrade():
    op.drop_index("ix_outreach_requests_issue_id", table_name="outreach_requests")
    op.drop_index("ix_outreach_requests_tenant_id", table_name="outreach_requests")
    op.drop_table("outreach_requests")
