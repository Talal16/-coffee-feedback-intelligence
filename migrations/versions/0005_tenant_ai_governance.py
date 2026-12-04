"""Add per-tenant external AI consent and monthly request budgets."""
from alembic import op
import sqlalchemy as sa

revision = "0005_tenant_ai_governance"
down_revision = "0004_public_rate_limits"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tenant_ai_settings",
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("monthly_request_limit", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("monthly_requests_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("period_key", sa.String(length=7), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("tenant_ai_settings")
