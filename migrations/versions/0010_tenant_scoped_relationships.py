"""Enforce tenant ownership across related catalog, order and webhook rows.

Existing rows are checked before constraints are added. The migration fails closed
rather than rewriting or silently dropping inconsistent relationships.
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_tenant_scoped_relationships"
down_revision = "0009_api_keys"
branch_labels = None
depends_on = None


def _assert_no_cross_tenant_or_orphaned_references(bind):
    checks = {
        "orders.branch_id": """
            SELECT count(*) FROM orders o
            WHERE o.branch_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM business_branches b
                WHERE b.id = o.branch_id AND b.tenant_id = o.tenant_id
            )
        """,
        "orders.customer_id": """
            SELECT count(*) FROM orders o
            WHERE o.customer_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM customers c
                WHERE c.id = o.customer_id AND c.tenant_id = o.tenant_id
            )
        """,
        "order_items.order_id": """
            SELECT count(*) FROM order_items i
            WHERE NOT EXISTS (
                SELECT 1 FROM orders o
                WHERE o.id = i.order_id AND o.tenant_id = i.tenant_id
            )
        """,
        "order_items.product_id": """
            SELECT count(*) FROM order_items i
            WHERE i.product_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM business_products p
                WHERE p.id = i.product_id AND p.tenant_id = i.tenant_id
            )
        """,
        "webhook_deliveries.endpoint_id": """
            SELECT count(*) FROM webhook_deliveries d
            WHERE NOT EXISTS (
                SELECT 1 FROM webhook_endpoints e
                WHERE e.id = d.endpoint_id AND e.tenant_id = d.tenant_id
            )
        """,
        "qr_targets.branch_id": """
            SELECT count(*) FROM qr_targets q
            WHERE q.branch_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM business_branches b
                WHERE b.id = q.branch_id AND b.tenant_id = q.tenant_id
            )
        """,
        "qr_targets.product_id": """
            SELECT count(*) FROM qr_targets q
            WHERE q.product_id IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM business_products p
                WHERE p.id = q.product_id AND p.tenant_id = q.tenant_id
            )
        """,
    }
    invalid = {
        name: bind.execute(sa.text(query)).scalar_one()
        for name, query in checks.items()
    }
    invalid = {name: count for name, count in invalid.items() if count}
    if invalid:
        details = ", ".join(f"{name}={count}" for name, count in sorted(invalid.items()))
        raise RuntimeError(
            "Cannot add tenant-scoped foreign keys; existing rows contain "
            f"orphaned or cross-tenant references: {details}. Repair data explicitly first."
        )


def upgrade():
    bind = op.get_bind()
    _assert_no_cross_tenant_or_orphaned_references(bind)

    with op.batch_alter_table("customers") as batch:
        batch.create_unique_constraint("uq_customers_id_tenant", ["id", "tenant_id"])

    with op.batch_alter_table("orders") as batch:
        batch.create_unique_constraint("uq_orders_id_tenant", ["id", "tenant_id"])
        batch.create_foreign_key(
            "fk_orders_branch_tenant",
            "business_branches",
            ["branch_id", "tenant_id"],
            ["id", "tenant_id"],
        )
        batch.create_foreign_key(
            "fk_orders_customer_tenant",
            "customers",
            ["customer_id", "tenant_id"],
            ["id", "tenant_id"],
        )

    with op.batch_alter_table("order_items") as batch:
        batch.create_foreign_key(
            "fk_order_items_order_tenant",
            "orders",
            ["order_id", "tenant_id"],
            ["id", "tenant_id"],
            ondelete="CASCADE",
        )
        batch.create_foreign_key(
            "fk_order_items_product_tenant",
            "business_products",
            ["product_id", "tenant_id"],
            ["id", "tenant_id"],
        )

    with op.batch_alter_table("webhook_endpoints") as batch:
        batch.create_unique_constraint(
            "uq_webhook_endpoints_id_tenant", ["id", "tenant_id"]
        )

    with op.batch_alter_table("webhook_deliveries") as batch:
        batch.create_foreign_key(
            "fk_webhook_deliveries_endpoint_tenant",
            "webhook_endpoints",
            ["endpoint_id", "tenant_id"],
            ["id", "tenant_id"],
        )

    with op.batch_alter_table("qr_targets") as batch:
        batch.create_foreign_key(
            "fk_qr_targets_branch_tenant",
            "business_branches",
            ["branch_id", "tenant_id"],
            ["id", "tenant_id"],
        )
        batch.create_foreign_key(
            "fk_qr_targets_product_tenant",
            "business_products",
            ["product_id", "tenant_id"],
            ["id", "tenant_id"],
        )


def downgrade():
    with op.batch_alter_table("qr_targets") as batch:
        batch.drop_constraint("fk_qr_targets_product_tenant", type_="foreignkey")
        batch.drop_constraint("fk_qr_targets_branch_tenant", type_="foreignkey")

    with op.batch_alter_table("webhook_deliveries") as batch:
        batch.drop_constraint(
            "fk_webhook_deliveries_endpoint_tenant", type_="foreignkey"
        )

    with op.batch_alter_table("webhook_endpoints") as batch:
        batch.drop_constraint(
            "uq_webhook_endpoints_id_tenant", type_="unique"
        )

    with op.batch_alter_table("order_items") as batch:
        batch.drop_constraint("fk_order_items_product_tenant", type_="foreignkey")
        batch.drop_constraint("fk_order_items_order_tenant", type_="foreignkey")

    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("fk_orders_customer_tenant", type_="foreignkey")
        batch.drop_constraint("fk_orders_branch_tenant", type_="foreignkey")
        batch.drop_constraint("uq_orders_id_tenant", type_="unique")

    with op.batch_alter_table("customers") as batch:
        batch.drop_constraint("uq_customers_id_tenant", type_="unique")
