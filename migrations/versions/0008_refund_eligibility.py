"""Add refund eligibility fields."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "tenants",
        sa.Column(
            "refund_window_days",
            sa.Integer(),
            server_default=sa.text("7"),
            nullable=False,
        ),
    )

    op.execute(
        "UPDATE tenants SET refund_window_days = 30 "
        "WHERE lower(slug) = 'globex'"
    )

    op.create_check_constraint(
        op.f("ck_tenants_refund_window_days"),
        "tenants",
        "refund_window_days BETWEEN 1 AND 365",
    )

    op.add_column(
        "orders",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("orders", "delivered_at")
    op.drop_constraint(
        op.f("ck_tenants_refund_window_days"),
        "tenants",
        type_="check",
    )
    op.drop_column("tenants", "refund_window_days")
