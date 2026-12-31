"""schema: products catalog, locations, payments, case messages

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"

NEW_TABLES = [
    "categories", "brands", "locations", "products",
    "inventory", "payments", "case_messages",
]


def _rls(table):
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(f"""
        CREATE POLICY tenant_isolation ON {table}
        FOR ALL
        USING (tenant_id = {CURRENT})
        WITH CHECK (tenant_id = {CURRENT})
    """)


def upgrade():
    # 1. tenants.refund_agent_limit
    op.add_column(
        "tenants",
        sa.Column(
            "refund_agent_limit",
            sa.Numeric(10, 2),
            nullable=False,
            server_default=sa.text("500.00"),
        ),
    )
    op.execute("ALTER TABLE tenants ADD CONSTRAINT ck_tenants_refund_agent_limit_nonnegative CHECK (refund_agent_limit >= 0)")

    # 2. users.role CHECK — add support_lead
    op.execute("ALTER TABLE users DROP CONSTRAINT ck_users_role")
    op.execute("ALTER TABLE users ADD CONSTRAINT ck_users_role CHECK (role in ('customer','support_agent','support_lead','admin'))")

    # 3. categories
    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_categories_tenant_id_slug"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_categories_tenant_id_id"),
        sa.ForeignKeyConstraint(["tenant_id", "parent_id"], ["categories.tenant_id", "categories.id"], name="fk_categories_tenant_id_parent_id_categories"),
    )

    # 4. brands
    op.create_table(
        "brands",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_brands_tenant_id_slug"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_brands_tenant_id_id"),
    )

    # 5. locations
    op.create_table(
        "locations",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("country", sa.String(), server_default=sa.text("'US'"), nullable=False),
        sa.UniqueConstraint("tenant_id", "id", name="uq_locations_tenant_id_id"),
        sa.CheckConstraint("kind in ('warehouse','store')", name="ck_locations_kind"),
    )

    # 6. products
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("sku", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("brand_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(), server_default=sa.text("'USD'"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.UniqueConstraint("tenant_id", "sku", name="uq_products_tenant_id_sku"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_products_tenant_id_id"),
        sa.ForeignKeyConstraint(["tenant_id", "brand_id"], ["brands.tenant_id", "brands.id"], name="fk_products_tenant_id_brand_id_brands"),
        sa.ForeignKeyConstraint(["tenant_id", "category_id"], ["categories.tenant_id", "categories.id"], name="fk_products_tenant_id_category_id_categories"),
        sa.CheckConstraint("unit_price >= 0", name="ck_products_unit_price_nonnegative"),
    )

    # 7. inventory
    op.create_table(
        "inventory",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.UniqueConstraint("tenant_id", "product_id", "location_id", name="uq_inventory_tenant_id_product_id_location_id"),
        sa.ForeignKeyConstraint(["tenant_id", "product_id"], ["products.tenant_id", "products.id"], name="fk_inventory_tenant_id_product_id_products"),
        sa.ForeignKeyConstraint(["tenant_id", "location_id"], ["locations.tenant_id", "locations.id"], name="fk_inventory_tenant_id_location_id_locations"),
        sa.CheckConstraint("quantity >= 0", name="ck_inventory_quantity_nonnegative"),
    )

    # 8. payments
    op.create_table(
        "payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(), server_default=sa.text("'USD'"), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id", "order_id"], ["orders.tenant_id", "orders.id"], name="fk_payments_tenant_id_order_id_orders"),
        sa.CheckConstraint("method in ('card','upi','paypal','store_credit','net30')", name="ck_payments_method"),
        sa.CheckConstraint("status in ('succeeded','pending','failed','refunded')", name="ck_payments_status"),
        sa.CheckConstraint("amount >= 0", name="ck_payments_amount_nonnegative"),
    )

    # 8b. support_cases: (tenant_id, id) unique for composite FK from case_messages
    op.execute(
        "ALTER TABLE support_cases "
        "ADD CONSTRAINT uq_support_cases_tenant_id_id UNIQUE (tenant_id, id)"
    )

    # 9. case_messages
    op.create_table(
        "case_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_role", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id", "case_id"], ["support_cases.tenant_id", "support_cases.id"], name="fk_case_messages_tenant_id_case_id_support_cases"),
        sa.ForeignKeyConstraint(["tenant_id", "sender_id"], ["users.tenant_id", "users.id"], name="fk_case_messages_tenant_id_sender_id_users"),
    )
    op.create_index("ix_case_messages_tenant_case_time", "case_messages", ["tenant_id", "case_id", "created_at"])

    # 10. orders.channel + location_id
    op.add_column("orders", sa.Column("channel", sa.String(), server_default=sa.text("'online'"), nullable=False))
    op.add_column("orders", sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_orders_location_id_locations", "orders", "locations", ["location_id"], ["id"])
    op.execute("ALTER TABLE orders ADD CONSTRAINT ck_orders_channel CHECK (channel in ('online','store'))")

    # 11. order_items.product_id
    op.add_column("order_items", sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_order_items_product_id_products", "order_items", "products", ["product_id"], ["id"])

    # 12. RLS on new tables
    for table in NEW_TABLES:
        _rls(table)


def downgrade():
    # drop RLS + tables (reverse order)
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_constraint("fk_order_items_product_id_products", "order_items", type_="foreignkey")
    op.drop_column("order_items", "product_id")

    op.execute("ALTER TABLE orders DROP CONSTRAINT ck_orders_channel")
    op.drop_constraint("fk_orders_location_id_locations", "orders", type_="foreignkey")
    op.drop_column("orders", "location_id")
    op.drop_column("orders", "channel")

    op.drop_index("ix_case_messages_tenant_case_time", table_name="case_messages")
    op.drop_table("case_messages")
    op.execute(
        "ALTER TABLE support_cases "
        "DROP CONSTRAINT uq_support_cases_tenant_id_id"
    )
    op.drop_table("payments")
    op.drop_table("inventory")
    op.drop_table("products")
    op.drop_table("locations")
    op.drop_table("brands")
    op.drop_table("categories")

    op.execute("ALTER TABLE users DROP CONSTRAINT ck_users_role")
    op.execute("ALTER TABLE users ADD CONSTRAINT ck_users_role CHECK (role in ('customer','support_agent','admin'))")

    op.execute("ALTER TABLE tenants DROP CONSTRAINT ck_tenants_refund_agent_limit_nonnegative")
    op.drop_column("tenants", "refund_agent_limit")
