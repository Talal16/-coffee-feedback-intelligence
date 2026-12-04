"""Add pseudonymous customer records and tenant-scoped orders."""
from alembic import op
import sqlalchemy as sa

revision = "0006_orders_customers"
down_revision = "0005_tenant_ai_governance"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customers",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("external_ref", sa.String(length=160), nullable=False),
        sa.Column("display_name", sa.String(length=160)),
        sa.Column("contact_hash", sa.String(length=64)),
        sa.Column("consent_status", sa.String(length=20), nullable=False),
        sa.Column("consent_updated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "external_ref", name="uq_customer_tenant_external_ref"),
    )
    op.create_index("ix_customers_tenant_id", "customers", ["tenant_id"])
    op.create_table(
        "orders",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column("branch_id", sa.String(length=100)),
        sa.Column("customer_id", sa.String(length=36), sa.ForeignKey("customers.id")),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "external_id", name="uq_order_tenant_external_id"),
    )
    op.create_index("ix_orders_tenant_occurred", "orders", ["tenant_id", "occurred_at"])
    op.create_table(
        "order_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("order_id", sa.String(length=36), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.String(length=100)),
        sa.Column("product_name", sa.String(length=160), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 3), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
    )
    op.create_index("ix_order_items_tenant_order", "order_items", ["tenant_id", "order_id"])


def downgrade():
    op.drop_index("ix_order_items_tenant_order", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_orders_tenant_occurred", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_customers_tenant_id", table_name="customers")
    op.drop_table("customers")
