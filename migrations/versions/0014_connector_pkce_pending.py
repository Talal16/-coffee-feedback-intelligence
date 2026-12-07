"""Store the encrypted PKCE verifier on the connector account between authorize and callback."""
from alembic import op
import sqlalchemy as sa

revision = "0014_connector_pkce_pending"
down_revision = "0013_connector_configs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("connector_accounts", sa.Column("pending_verifier_encrypted", sa.Text(), nullable=True))
    op.add_column(
        "connector_accounts",
        sa.Column("pending_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("connector_accounts", "pending_started_at")
    op.drop_column("connector_accounts", "pending_verifier_encrypted")
