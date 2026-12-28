from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("DROP INDEX uq_refund_pending")
    op.execute("CREATE UNIQUE INDEX uq_refund_active ON refund_requests (order_id) "
               "WHERE status IN ('pending', 'approved')")


def downgrade():
    op.execute("DROP INDEX uq_refund_active")
    op.execute("CREATE UNIQUE INDEX uq_refund_pending ON refund_requests (order_id) "
               "WHERE status = 'pending'")
