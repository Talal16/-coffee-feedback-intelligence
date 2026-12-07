"""Per-tenant feature switches so each owner can turn features on or off."""
from alembic import op
import sqlalchemy as sa

revision = "0015_tenant_features"
down_revision = "0014_connector_pkce_pending"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tenant_features",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "key", name="uq_tenant_feature_key"),
    )
    op.create_index("ix_tenant_features_tenant_id", "tenant_features", ["tenant_id"])


def downgrade():
    op.drop_index("ix_tenant_features_tenant_id", table_name="tenant_features")
    op.drop_table("tenant_features")
