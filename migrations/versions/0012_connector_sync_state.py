"""Add sync state to connector accounts."""
from alembic import op
import sqlalchemy as sa

revision = "0012_connector_sync_state"
down_revision = "0011_connector_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("connector_accounts", sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("connector_accounts", sa.Column("last_error_code", sa.String(60), nullable=True))


def downgrade():
    op.drop_column("connector_accounts", "last_error_code")
    op.drop_column("connector_accounts", "last_sync_at")
