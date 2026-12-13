"""One thread per customer feedback (customer, staff and Rafiq messages) and the 'fixed' notice marker on cases."""
from alembic import op
import sqlalchemy as sa

revision = "0027_feedback_threads"
down_revision = "0026_customer_portal"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feedback_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("author", sa.String(20), nullable=False),  # customer | staff | rafiq
        sa.Column("author_label", sa.String(80), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("whatsapp_message_id", sa.String(36), nullable=True),
        sa.Column("whatsapp_note", sa.String(60), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_feedback_messages_case", "feedback_messages", ["tenant_id", "case_id", "created_at"])
    with op.batch_alter_table("feedback_cases") as batch:
        batch.add_column(sa.Column("issue_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("fixed_notified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    with op.batch_alter_table("feedback_cases") as batch:
        batch.drop_column("fixed_notified_at")
        batch.drop_column("issue_id")
    op.drop_index("ix_feedback_messages_case", table_name="feedback_messages")
    op.drop_table("feedback_messages")
