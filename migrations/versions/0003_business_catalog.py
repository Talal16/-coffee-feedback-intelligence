"""Add tenant-owned business branches and products."""
from alembic import op
import sqlalchemy as sa

revision = "0003_business_catalog"
down_revision = "0002_analysis_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "business_branches",
        sa.Column("id", sa.String(length=100), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("address", sa.String(length=300)),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "id", name="uq_branch_tenant_id"),
    )
    op.create_index("ix_business_branches_tenant_id", "business_branches", ["tenant_id"])
    op.create_table(
        "business_products",
        sa.Column("id", sa.String(length=100), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=100)),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "id", name="uq_product_tenant_id"),
    )
    op.create_index("ix_business_products_tenant_id", "business_products", ["tenant_id"])


def downgrade():
    op.drop_index("ix_business_products_tenant_id", table_name="business_products")
    op.drop_table("business_products")
    op.drop_index("ix_business_branches_tenant_id", table_name="business_branches")
    op.drop_table("business_branches")
