from alembic import op
from sqlalchemy.engine import make_url

from app.core.config import settings

revision = "0003"
down_revision = "0002"

TABLES = ["users", "orders", "documents", "chunks", "conversations",
          "messages", "refund_requests", "audit_logs"]
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    password = make_url(settings.app_database_url).password
    op.execute(f"CREATE ROLE copilot_app LOGIN PASSWORD '{password}'")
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
    op.execute("DROP OWNED BY copilot_app")
    op.execute("DROP ROLE copilot_app")
