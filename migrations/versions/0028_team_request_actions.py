"""Rafiq as secretary: an approved WhatsApp team request maps to one whitelisted action, run once."""
from alembic import op
import sqlalchemy as sa

revision = "0028_team_request_actions"
down_revision = "0027_feedback_threads"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("whatsapp_team_requests") as batch:
        batch.add_column(sa.Column("action", sa.String(30), nullable=False, server_default="none"))
        batch.add_column(sa.Column("action_args", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("result", sa.String(200), nullable=True))


def downgrade():
    with op.batch_alter_table("whatsapp_team_requests") as batch:
        batch.drop_column("result")
        batch.drop_column("executed_at")
        batch.drop_column("action_args")
        batch.drop_column("action")
