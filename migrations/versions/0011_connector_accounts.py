"""Add encrypted OAuth connector accounts."""
from alembic import op
import sqlalchemy as sa

revision = "0011_connector_accounts"
down_revision = "0010_issue_measurement"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "connector_accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("encrypted_tokens", sa.Text(), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "provider", name="uq_connector_tenant_provider"),
    )
    op.create_index("ix_connector_accounts_tenant_id", "connector_accounts", ["tenant_id"])


def downgrade():
    op.drop_index("ix_connector_accounts_tenant_id", table_name="connector_accounts")
    op.drop_table("connector_accounts")
