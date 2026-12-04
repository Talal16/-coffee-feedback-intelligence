"""Add privacy-preserving public endpoint rate-limit buckets."""
from alembic import op
import sqlalchemy as sa

revision = "0004_public_rate_limits"
down_revision = "0003_business_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "public_rate_limits",
        sa.Column("bucket_key", sa.String(length=64), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_public_rate_limits_tenant_id", "public_rate_limits", ["tenant_id"])


def downgrade():
    op.drop_index("ix_public_rate_limits_tenant_id", table_name="public_rate_limits")
    op.drop_table("public_rate_limits")
