"""Owner WhatsApp channel (Cloud API): contacts with opt-in, messages, templates, standing rules."""
from alembic import op
import sqlalchemy as sa

revision = "0020_whatsapp_owner_channel"
down_revision = "0019_invitations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "whatsapp_contacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("phone_e164", sa.String(20), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("team_role", sa.String(20), nullable=True),
        sa.Column("opt_in_status", sa.String(20), nullable=False),
        sa.Column("opt_in_source", sa.String(120), nullable=False),
        sa.Column("opt_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_inbound_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "phone_e164", name="uq_whatsapp_contacts_phone"),
    )
    op.create_index("ix_whatsapp_contacts_tenant_id", "whatsapp_contacts", ["tenant_id"])
    op.create_table(
        "whatsapp_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("contact_id", sa.String(36), sa.ForeignKey("whatsapp_contacts.id"), nullable=True),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("template_name", sa.String(120), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=True),
        sa.Column("wa_message_id", sa.String(160), nullable=True),
        sa.Column("requested_by", sa.String(160), nullable=False),
        sa.Column("decided_by", sa.String(160), nullable=True),
        sa.Column("error", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_whatsapp_messages_idempotency"),
    )
    op.create_index("ix_whatsapp_messages_wa_id", "whatsapp_messages", ["wa_message_id"])
    op.create_index("ix_whatsapp_messages_tenant_created", "whatsapp_messages", ["tenant_id", "created_at"])
    op.create_table(
        "whatsapp_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("language", sa.String(20), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "name", "language", name="uq_whatsapp_templates_name"),
    )
    op.create_table(
        "whatsapp_rules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("contact_id", sa.String(36), sa.ForeignKey("whatsapp_contacts.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("template_name", sa.String(120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("enabled_by", sa.String(160), nullable=True),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_whatsapp_rules_tenant_id", "whatsapp_rules", ["tenant_id"])


def downgrade():
    op.drop_index("ix_whatsapp_rules_tenant_id", table_name="whatsapp_rules")
    op.drop_table("whatsapp_rules")
    op.drop_table("whatsapp_templates")
    op.drop_index("ix_whatsapp_messages_tenant_created", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_wa_id", table_name="whatsapp_messages")
    op.drop_table("whatsapp_messages")
    op.drop_index("ix_whatsapp_contacts_tenant_id", table_name="whatsapp_contacts")
    op.drop_table("whatsapp_contacts")
