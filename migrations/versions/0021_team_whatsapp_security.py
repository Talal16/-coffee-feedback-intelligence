"""Team WhatsApp security: first-contact verification, per-member hourly cap, and a one-tap stop."""
from alembic import op
import sqlalchemy as sa

revision = "0021_team_whatsapp_security"
down_revision = "0020_whatsapp_owner_channel"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("whatsapp_contacts") as batch:
        batch.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("verify_code_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("verify_expires_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("verify_attempts", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("team_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("hour_window_start", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("hour_window_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("whatsapp_contacts") as batch:
        for name in ("hour_window_count", "hour_window_start", "team_active", "verify_attempts",
                     "verify_expires_at", "verify_code_hash", "verified_at"):
            batch.drop_column(name)
