"""Team write requests over WhatsApp: stored as pending data until the owner decides."""
from alembic import op
import sqlalchemy as sa

revision = "0022_whatsapp_team_requests"
down_revision = "0021_team_whatsapp_security"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "whatsapp_team_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("contact_id", sa.String(36), nullable=False),
        sa.Column("body", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("decided_by", sa.String(80), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_whatsapp_team_requests_tenant_id", "whatsapp_team_requests", ["tenant_id"])
    op.create_index("ix_whatsapp_team_requests_contact_id", "whatsapp_team_requests", ["contact_id"])


def downgrade():
    op.drop_index("ix_whatsapp_team_requests_contact_id", table_name="whatsapp_team_requests")
    op.drop_index("ix_whatsapp_team_requests_tenant_id", table_name="whatsapp_team_requests")
    op.drop_table("whatsapp_team_requests")
