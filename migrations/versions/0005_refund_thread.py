import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column("refund_requests", sa.Column("thread_id", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("refund_requests", "thread_id")
