"""Add tenant-safe order and shipment support."""

from alembic import op
import sqlalchemy as sa


revision = "4b27ee05910a"
down_revision = "0009"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    # Order item snapshots.
    op.create_table(
        "order_items",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.String(), nullable=False),
        sa.Column("sku", sa.String(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(), server_default=sa.text("'USD'"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_order_items_quantity_positive")),
        sa.CheckConstraint("unit_price >= 0", name=op.f("ck_order_items_unit_price_nonnegative")),
        sa.CheckConstraint("line_total >= 0", name=op.f("ck_order_items_line_total_nonnegative")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["orders.tenant_id", "orders.id"],
            name="fk_order_items_tenant_id_order_id_orders",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"],
            name="fk_order_items_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_order_items_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "order_id", "id",
            name="uq_order_items_tenant_id_order_id_id",
        ),
    )

    # Shipments.
    op.create_table(
        "shipments",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("carrier", sa.String(), nullable=True),
        sa.Column("tracking_number", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default="pending", nullable=False),
        sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_delivery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status in ('pending','shipped','in_transit','delivered','exception','cancelled')",
            name=op.f("ck_shipments_status"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["orders.tenant_id", "orders.id"],
            name="fk_shipments_tenant_id_order_id_orders",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"],
            name="fk_shipments_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_shipments"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_shipments_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "order_id", "id",
            name="uq_shipments_tenant_id_order_id_id",
        ),
    )

    # Connect shipment quantities to order item quantities.
    op.create_table(
        "shipment_items",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("shipment_id", sa.Uuid(), nullable=False),
        sa.Column("order_item_id", sa.Uuid(), nullable=False),
        sa.Column("shipped_quantity", sa.Integer(), nullable=False),
        sa.Column("delivered_quantity", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "shipped_quantity > 0",
            name=op.f("ck_shipment_items_shipped_quantity_positive"),
        ),
        sa.CheckConstraint(
            "delivered_quantity >= 0 AND delivered_quantity <= shipped_quantity",
            name=op.f("ck_shipment_items_delivered_quantity_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id", "shipment_id"],
            ["shipments.tenant_id", "shipments.order_id", "shipments.id"],
            name="fk_shipment_items_tenant_id_order_id_shipment_id_shipments",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id", "order_item_id"],
            ["order_items.tenant_id", "order_items.order_id", "order_items.id"],
            name="fk_shipment_items_tenant_id_order_id_order_item_id_order_items",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"],
            name="fk_shipment_items_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_shipment_items"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_shipment_items_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "shipment_id", "order_item_id",
            name="uq_shipment_items_tenant_id_shipment_id_order_item_id",
        ),
    )

    # Shipment tracking history. Events are append-only for the application role.
    op.create_table(
        "shipment_events",
        sa.Column("shipment_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "shipment_id"],
            ["shipments.tenant_id", "shipments.id"],
            name="fk_shipment_events_tenant_id_shipment_id_shipments",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"],
            name="fk_shipment_events_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_shipment_events"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_shipment_events_tenant_id_id"),
    )

    op.create_index(
        "ix_shipment_events_tenant_shipment_time",
        "shipment_events",
        ["tenant_id", "shipment_id", "occurred_at"],
    )

    # Tenant isolation and application permissions.
    for table in ("order_items", "shipments", "shipment_items", "shipment_events"):
        op.execute(f"GRANT SELECT, INSERT ON {table} TO copilot_app"
                   if table == "shipment_events"
                   else f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO copilot_app")

        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

        op.execute(f"""
            CREATE POLICY tenant_isolation ON {table}
            FOR ALL
            USING (tenant_id = {CURRENT})
            WITH CHECK (tenant_id = {CURRENT})
        """)


def downgrade() -> None:
    for table in ("order_items", "shipments", "shipment_items", "shipment_events"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_index(
        "ix_shipment_events_tenant_shipment_time",
        table_name="shipment_events",
    )

    op.drop_table("shipment_events")
    op.drop_table("shipment_items")
    op.drop_table("shipments")
    op.drop_table("order_items")



