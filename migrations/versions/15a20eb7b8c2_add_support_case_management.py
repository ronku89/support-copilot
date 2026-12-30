"""Add tenant-safe support case management."""

from alembic import op
import sqlalchemy as sa


revision = "15a20eb7b8c2"
down_revision = "4b27ee05910a"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "support_cases",
        sa.Column("case_number", sa.String(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(), server_default="open", nullable=False),
        sa.Column("priority", sa.String(), server_default="normal", nullable=False),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "priority in ('low','normal','high','urgent')",
            name=op.f("ck_support_cases_priority"),
        ),
        sa.CheckConstraint(
            "status in ('open','in_progress','resolved','closed')",
            name=op.f("ck_support_cases_status"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assigned_to"],
            ["users.tenant_id", "users.id"],
            name="fk_support_cases_tenant_id_assigned_to_users",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "customer_id"],
            ["users.tenant_id", "users.id"],
            name="fk_support_cases_tenant_id_customer_id_users",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["orders.tenant_id", "orders.id"],
            name="fk_support_cases_tenant_id_order_id_orders",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_support_cases_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_support_cases")),
        sa.UniqueConstraint(
            "tenant_id", "case_number",
            name="uq_support_cases_tenant_id_case_number",
        ),
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON support_cases TO copilot_app")
    op.execute("ALTER TABLE support_cases ENABLE ROW LEVEL SECURITY")

    op.execute(f"""
        CREATE POLICY tenant_isolation ON support_cases
        FOR ALL
        USING (tenant_id = {CURRENT})
        WITH CHECK (tenant_id = {CURRENT})
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON support_cases")
    op.execute("ALTER TABLE support_cases DISABLE ROW LEVEL SECURITY")
    op.drop_table("support_cases")
