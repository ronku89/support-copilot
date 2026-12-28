from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("CREATE UNIQUE INDEX uq_refund_pending ON refund_requests (order_id) "
               "WHERE status = 'pending'")


def downgrade():
    op.execute("DROP INDEX uq_refund_pending")
