"""Customer portal (PWA): optional registration with explicit consent, a followable case per QR feedback, photos."""
from alembic import op
import sqlalchemy as sa

revision = "0026_customer_portal"
down_revision = "0025_tenant_branding"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "portal_customers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("phone_e164", sa.String(20), nullable=True),
        sa.Column("email", sa.String(254), nullable=True),
        sa.Column("consent_store", sa.Boolean(), nullable=False),
        sa.Column("consent_contact", sa.Boolean(), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("whatsapp_contact_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_portal_customers_tenant_id", "portal_customers", ["tenant_id"])

    op.create_table(
        "feedback_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("feedback_id", sa.String(36), nullable=False, unique=True),
        sa.Column("qr_target_id", sa.String(36), nullable=True),
        sa.Column("portal_customer_id", sa.String(36), nullable=True),
        sa.Column("receipt_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("status_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_feedback_cases_tenant_created", "feedback_cases", ["tenant_id", "created_at"])
    op.create_index("ix_feedback_cases_customer", "feedback_cases", ["portal_customer_id"])

    op.create_table(
        "feedback_attachments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("content_type", sa.String(40), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_feedback_attachments_case", "feedback_attachments", ["tenant_id", "case_id"])


def downgrade():
    op.drop_index("ix_feedback_attachments_case", table_name="feedback_attachments")
    op.drop_table("feedback_attachments")
    op.drop_index("ix_feedback_cases_customer", table_name="feedback_cases")
    op.drop_index("ix_feedback_cases_tenant_created", table_name="feedback_cases")
    op.drop_table("feedback_cases")
    op.drop_index("ix_portal_customers_tenant_id", table_name="portal_customers")
    op.drop_table("portal_customers")
