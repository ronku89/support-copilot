"""Grant application access to case messages."""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON case_messages TO copilot_app")


def downgrade():
    op.execute("REVOKE ALL PRIVILEGES ON case_messages FROM copilot_app")
