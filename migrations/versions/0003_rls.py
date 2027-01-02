from alembic import op
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import settings

revision = "0003"
down_revision = "0002"

TABLES = ["users", "orders", "documents", "chunks", "conversations",
          "messages", "refund_requests", "audit_logs"]
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    password = make_url(settings.app_database_url).password
    if not password:
        raise RuntimeError("APP_DATABASE_URL must contain a password.")

    connection = op.get_bind()
    connection.execute(
        text("SELECT set_config('app.migration_app_password', :password, true)"),
        {"password": password},
    )

    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'copilot_app'
            ) THEN
                EXECUTE format(
                    'CREATE ROLE copilot_app LOGIN PASSWORD %L',
                    current_setting('app.migration_app_password')
                );
            END IF;
        END
        $$
    """)
    op.execute("GRANT USAGE ON SCHEMA public TO copilot_app")
    op.execute("GRANT SELECT ON tenants TO copilot_app")
    for table in TABLES:
        rights = "SELECT, INSERT"
        if table != "audit_logs":
            rights += ", UPDATE, DELETE"
        op.execute(f"GRANT {rights} ON {table} TO copilot_app")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} "
                   f"USING (tenant_id = {CURRENT})")


def downgrade():
    for table in TABLES:
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL PRIVILEGES ON {table} FROM copilot_app")

    op.execute("REVOKE SELECT ON tenants FROM copilot_app")
    op.execute("REVOKE USAGE ON SCHEMA public FROM copilot_app")
