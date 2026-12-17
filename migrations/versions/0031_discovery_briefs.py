"""Persist the agent's discovery handoff per tenant."""
from alembic import op
import sqlalchemy as sa

revision = "0031_discovery_briefs"
down_revision = "0030_issue_origin"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "discovery_briefs",
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("discovery_briefs")
