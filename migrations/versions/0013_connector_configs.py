"""Per-tenant connector configuration stored in the database."""
from alembic import op
import sqlalchemy as sa

revision = "0013_connector_configs"
down_revision = "0012_connector_sync_state"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "connector_configs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("client_id", sa.String(200), nullable=False),
        sa.Column("encrypted_client_secret", sa.Text(), nullable=True),
        sa.Column("settings_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "provider", name="uq_connector_config_tenant_provider"),
    )
    op.create_index("ix_connector_configs_tenant_id", "connector_configs", ["tenant_id"])


def downgrade():
    op.drop_index("ix_connector_configs_tenant_id", table_name="connector_configs")
    op.drop_table("connector_configs")
