"""Issues (actions) need owner approval before they become work. Existing issues were created by the owner and are backfilled as approved."""
from alembic import op
import sqlalchemy as sa

revision = "0023_issue_owner_approval"
down_revision = "0022_whatsapp_team_requests"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("issues") as batch:
        batch.add_column(sa.Column("approval_status", sa.String(20), nullable=False, server_default="approved"))
        batch.add_column(sa.Column("approved_by", sa.String(80), nullable=True))
        batch.add_column(sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("issues") as batch:
        batch.alter_column("approval_status", server_default=None)


def downgrade():
    with op.batch_alter_table("issues") as batch:
        batch.drop_column("approved_at")
        batch.drop_column("approved_by")
        batch.drop_column("approval_status")
