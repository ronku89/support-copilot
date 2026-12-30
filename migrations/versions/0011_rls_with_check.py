from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

TABLES = [
    "users", "orders", "documents", "chunks", "conversations",
    "messages", "refund_requests", "audit_logs",
]
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    for table in TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"""
            CREATE POLICY tenant_isolation ON {table}
            FOR ALL
            USING (tenant_id = {CURRENT})
            WITH CHECK (tenant_id = {CURRENT})
        """)


def downgrade():
    for table in TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"""
            CREATE POLICY tenant_isolation ON {table}
            FOR ALL
            USING (tenant_id = {CURRENT})
        """)
