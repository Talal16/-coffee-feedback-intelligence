"""Owner branding: the business logo (sanitised SVG or PNG) stored per tenant, plus a PNG rendition for posters."""
from alembic import op
import sqlalchemy as sa

revision = "0025_tenant_branding"
down_revision = "0024_action_tasks"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tenant_brand_assets",
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("kind", sa.String(20), primary_key=True),  # logo | logo_raster
        sa.Column("content_type", sa.String(40), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(160), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("tenant_brand_assets")
