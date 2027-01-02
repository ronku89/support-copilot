"""Introduce customer business identity separately from login users."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    op.create_table(
        "customers",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_number", sa.String(), nullable=False),
        sa.Column("display_name", sa.String(), nullable=True),
        sa.Column("customer_type", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_customers_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_customers"),
        sa.UniqueConstraint(
            "tenant_id", "id", name="uq_customers_tenant_id_id"
        ),
        sa.UniqueConstraint(
            "tenant_id", "customer_number",
            name="uq_customers_tenant_id_customer_number",
        ),
        sa.CheckConstraint(
            "customer_type IN ('retail', 'wholesale')",
            name="ck_customers_customer_type",
        ),
    )

    op.add_column(
        "users",
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )

    # Preserve existing customer identity using a deterministic one-to-one
    # mapping. Existing user IDs and ownership references remain unchanged.
    op.execute("""
        INSERT INTO customers (
            id, tenant_id, customer_number, display_name,
            customer_type, created_at
        )
        SELECT
            id,
            tenant_id,
            'LEGACY-' || replace(id::text, '-', ''),
            NULL,
            customer_type,
            created_at
        FROM users
        WHERE role = 'customer'
    """)

    op.execute("""
        UPDATE users
        SET customer_id = id
        WHERE role = 'customer'
    """)

    op.create_foreign_key(
        "fk_users_tenant_id_customer_id_customers",
        "users",
        "customers",
        ["tenant_id", "customer_id"],
        ["tenant_id", "id"],
    )

    op.execute("ALTER TABLE customers ENABLE ROW LEVEL SECURITY")
    op.execute(f"""
        CREATE POLICY tenant_isolation ON customers
        FOR ALL
        USING (tenant_id = {CURRENT})
        WITH CHECK (tenant_id = {CURRENT})
    """)

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON customers TO copilot_app"
    )


def downgrade():
    op.execute("REVOKE ALL PRIVILEGES ON customers FROM copilot_app")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON customers")
    op.execute("ALTER TABLE customers DISABLE ROW LEVEL SECURITY")

    op.drop_constraint(
        "fk_users_tenant_id_customer_id_customers",
        "users",
        type_="foreignkey",
    )
    op.drop_column("users", "is_active")
    op.drop_column("users", "customer_id")
    op.drop_table("customers")
