"""Initial CFI tenant, feedback, pipeline, issue and QR schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("business_type", sa.String(length=80), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "feedback",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("external_id", sa.String(length=200)),
        sa.Column("rating", sa.Integer()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("branch_id", sa.String(length=100)),
        sa.Column("product_id", sa.String(length=100)),
        sa.Column("customer_ref", sa.String(length=160)),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("quality_status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "source", "content_hash", name="uq_feedback_dedupe"),
        sa.UniqueConstraint("tenant_id", "source", "external_id", name="uq_feedback_external_id"),
    )
    op.create_index("ix_feedback_tenant_id", "feedback", ["tenant_id"])
    op.create_index("ix_feedback_tenant_created", "feedback", ["tenant_id", "created_at"])
    op.create_table(
        "collection_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("source_id", sa.String(length=100), nullable=False),
        sa.Column("connector_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("collected", sa.Integer(), nullable=False),
        sa.Column("failed", sa.Integer(), nullable=False),
        sa.Column("permissions_verified", sa.Boolean(), nullable=False),
        sa.Column("metadata_preserved", sa.Boolean(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_collection_runs_tenant_id", "collection_runs", ["tenant_id"])
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("records_covered", sa.Integer(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_analysis_runs_tenant_id", "analysis_runs", ["tenant_id"])
    op.create_table(
        "issues",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("owner", sa.String(length=160)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_issues_tenant_id", "issues", ["tenant_id"])
    op.create_table(
        "qr_targets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("token", sa.String(length=64), nullable=False, unique=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("branch_id", sa.String(length=100)),
        sa.Column("product_id", sa.String(length=100)),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qr_targets_token", "qr_targets", ["token"])
    op.create_index("ix_qr_targets_tenant_id", "qr_targets", ["tenant_id"])


def downgrade():
    op.drop_index("ix_qr_targets_tenant_id", table_name="qr_targets")
    op.drop_index("ix_qr_targets_token", table_name="qr_targets")
    op.drop_table("qr_targets")
    op.drop_index("ix_issues_tenant_id", table_name="issues")
    op.drop_table("issues")
    op.drop_index("ix_analysis_runs_tenant_id", table_name="analysis_runs")
    op.drop_table("analysis_runs")
    op.drop_index("ix_collection_runs_tenant_id", table_name="collection_runs")
    op.drop_table("collection_runs")
    op.drop_index("ix_feedback_tenant_created", table_name="feedback")
    op.drop_index("ix_feedback_tenant_id", table_name="feedback")
    op.drop_table("feedback")
    op.drop_table("tenants")
