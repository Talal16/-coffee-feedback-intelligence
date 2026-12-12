"""Issues (actions) need owner approval before they become work. Existing issues were created by the owner and are backfilled as approved."""
from alembic import op
import sqlalchemy as sa

revision = "0023_issue_owner_approval"
down_revision = "0022_whatsapp_team_requests"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("issues", sa.Column("approval_status", sa.String(20), nullable=False, server_default="approved"))
    op.add_column("issues", sa.Column("approved_by", sa.String(80), nullable=True))
    op.add_column("issues", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("issues", "approval_status", server_default=None)


def downgrade():
    op.drop_column("issues", "approved_at")
    op.drop_column("issues", "approved_by")
    op.drop_column("issues", "approval_status")
