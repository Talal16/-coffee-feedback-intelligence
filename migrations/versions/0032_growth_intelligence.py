"""Rafiq Growth Intelligence: aggregate-only product analytics, isolated from tenant data."""
from alembic import op
import sqlalchemy as sa

revision = "0032_growth_intelligence"
down_revision = "0031_discovery_briefs"
branch_labels = None
depends_on = None

DIMENSIONS = [("event_name", 40), ("source_platform", 30), ("distribution_channel", 30), ("campaign_id", 40),
              ("product_id", 30), ("skill_id", 40), ("event_status", 20), ("problem_category", 30),
              ("industry_category", 30), ("research_category", 30), ("experiment_status", 20), ("language", 5),
              ("identity_version", 20), ("package_version", 20)]


def upgrade():
    op.create_table(
        "growth_event_receipts",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_growth_event_receipts_received_at", "growth_event_receipts", ["received_at"])
    op.create_table(
        "growth_daily_counts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dimension_key", sa.String(64), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        *[sa.Column(name, sa.String(size), nullable=False) for name, size in DIMENSIONS],
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("dimension_key", name="uq_growth_daily_counts_dimension_key"),
    )
    op.create_index("ix_growth_daily_counts_day", "growth_daily_counts", ["day"])
    op.create_index("ix_growth_daily_counts_event_name", "growth_daily_counts", ["event_name"])
    op.create_table(
        "growth_rate_buckets",
        sa.Column("bucket_key", sa.String(64), primary_key=True),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_growth_rate_buckets_updated_at", "growth_rate_buckets", ["updated_at"])
    op.create_table(
        "growth_access_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=False),
    )
    op.create_index("ix_growth_access_log_occurred_at", "growth_access_log", ["occurred_at"])


def downgrade():
    for table in ("growth_access_log", "growth_rate_buckets", "growth_daily_counts", "growth_event_receipts"):
        op.drop_table(table)
