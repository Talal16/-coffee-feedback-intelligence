"""Distinct-business guard for business-dimension segments in Rafiq Growth Intelligence."""
from alembic import op
import sqlalchemy as sa

revision = "0033_growth_segment_contributors"
down_revision = "0032_growth_intelligence"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "growth_segment_contributors",
        sa.Column("row_key", sa.String(64), primary_key=True),
        sa.Column("month", sa.String(7), nullable=False),
        sa.Column("dimension", sa.String(30), nullable=False),
        sa.Column("value", sa.String(30), nullable=False),
        sa.Column("contributor", sa.String(64), nullable=False),
    )
    op.create_index("ix_growth_segment_contributors_month", "growth_segment_contributors", ["month"])


def downgrade():
    op.drop_table("growth_segment_contributors")
