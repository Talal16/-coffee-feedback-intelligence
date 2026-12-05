"""Add measurable baseline, target and outcome fields to issues (actions)."""
from alembic import op
import sqlalchemy as sa

revision = "0010_issue_measurement"
down_revision = "0009_api_keys"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("issues", sa.Column("metric_name", sa.String(80), nullable=True))
    op.add_column("issues", sa.Column("metric_direction", sa.String(10), nullable=True))
    op.add_column("issues", sa.Column("baseline_value", sa.Float(), nullable=True))
    op.add_column("issues", sa.Column("target_value", sa.Float(), nullable=True))
    op.add_column("issues", sa.Column("outcome_value", sa.Float(), nullable=True))
    op.add_column("issues", sa.Column("outcome_note", sa.Text(), nullable=False, server_default=""))
    op.add_column("issues", sa.Column("outcome_recorded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    for column in ("outcome_recorded_at", "outcome_note", "outcome_value", "target_value",
                   "baseline_value", "metric_direction", "metric_name"):
        op.drop_column("issues", column)
