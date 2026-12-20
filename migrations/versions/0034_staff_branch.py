"""Restrict staff credentials to one branch."""
from alembic import op
import sqlalchemy as sa

revision = "0034_staff_branch"
down_revision = "0033_growth_segment_contributors"
branch_labels = depends_on = None


def upgrade():
    op.add_column("api_keys", sa.Column("branch_id", sa.String(100), nullable=True))


def downgrade():
    op.execute("UPDATE api_keys SET revoked_at = CURRENT_TIMESTAMP WHERE role = 'staff' AND revoked_at IS NULL")
    op.drop_column("api_keys", "branch_id")
