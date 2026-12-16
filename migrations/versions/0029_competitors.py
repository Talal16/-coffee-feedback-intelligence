"""Competitors, their owner-approved public pages, and public opinion kept apart from the owner's feedback."""
from alembic import op
import sqlalchemy as sa

revision = "0029_competitors"
down_revision = "0028_team_request_actions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "competitors",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("name_key", sa.String(160), nullable=False),
        sa.Column("area", sa.String(160), nullable=False, server_default=""),
        sa.Column("business_type", sa.String(80), nullable=False, server_default=""),
        sa.Column("price_level", sa.String(20), nullable=False, server_default="unknown"),
        sa.Column("links", sa.JSON(), nullable=False),
        sa.Column("reason", sa.String(600), nullable=False, server_default=""),
        sa.Column("evidence_links", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="suggested"),
        sa.Column("origin", sa.String(20), nullable=False, server_default="rafiq"),
        sa.Column("decided_by", sa.String(80), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "name_key", name="uq_competitor_tenant_name"),
    )
    op.create_index("ix_competitors_tenant_id", "competitors", ["tenant_id"])
    op.create_table(
        "competitor_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("competitor_id", sa.String(36), sa.ForeignKey("competitors.id"), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("host", sa.String(255), nullable=False),
        sa.Column("approved_by", sa.String(80), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_result", sa.String(80), nullable=True),
        sa.UniqueConstraint("competitor_id", "url", name="uq_competitor_source_url"),
    )
    op.create_index("ix_competitor_sources_tenant_id", "competitor_sources", ["tenant_id"])
    op.create_index("ix_competitor_sources_host", "competitor_sources", ["host", "last_run_at"])
    op.create_table(
        "competitor_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("competitor_id", sa.String(36), sa.ForeignKey("competitors.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="opinion"),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("competitor_id", "content_hash", name="uq_competitor_item_hash"),
    )
    op.create_index("ix_competitor_items_tenant_competitor", "competitor_items", ["tenant_id", "competitor_id"])


def downgrade():
    op.drop_table("competitor_items")
    op.drop_table("competitor_sources")
    op.drop_table("competitors")
