from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    op.execute("""
        CREATE TABLE checkpoint_thread_owners (
            thread_id TEXT PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)

    op.execute("""
        CREATE INDEX checkpoint_thread_owners_tenant_idx
        ON checkpoint_thread_owners(tenant_id)
    """)

    op.execute("""
        GRANT SELECT, INSERT
        ON checkpoint_thread_owners TO copilot_app
    """)

    op.execute("""
        ALTER TABLE checkpoint_thread_owners ENABLE ROW LEVEL SECURITY
    """)

    op.execute(f"""
        CREATE POLICY checkpoint_owner_tenant_isolation
        ON checkpoint_thread_owners
        FOR ALL
        USING (tenant_id = {CURRENT})
        WITH CHECK (tenant_id = {CURRENT})
    """)

    for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

        op.execute(f"""
            CREATE POLICY checkpoint_tenant_isolation
            ON {table}
            FOR ALL
            USING (
                EXISTS (
                    SELECT 1
                    FROM checkpoint_thread_owners AS owner
                    WHERE owner.thread_id = {table}.thread_id
                      AND owner.tenant_id = {CURRENT}
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1
                    FROM checkpoint_thread_owners AS owner
                    WHERE owner.thread_id = {table}.thread_id
                      AND owner.tenant_id = {CURRENT}
                )
            )
        """)

    op.execute("""
        REVOKE INSERT, UPDATE, DELETE
        ON checkpoint_migrations FROM copilot_app
    """)


def downgrade():
    for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
        op.execute(f"DROP POLICY IF EXISTS checkpoint_tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.execute("""
        DROP POLICY IF EXISTS checkpoint_owner_tenant_isolation
        ON checkpoint_thread_owners
    """)
    op.execute("DROP TABLE checkpoint_thread_owners")

    op.execute("""
        GRANT INSERT, UPDATE, DELETE
        ON checkpoint_migrations TO copilot_app
    """)
