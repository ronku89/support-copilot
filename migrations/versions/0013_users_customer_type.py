"""users.customer_type -- retail/wholesale flag for customers

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("customer_type", sa.String(), nullable=True))
    op.execute(
        "UPDATE users SET customer_type = 'retail' "
        "WHERE role = 'customer' AND customer_type IS NULL"
    )
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_customer_type "
        "CHECK (customer_type IS NULL OR customer_type IN ('retail','wholesale'))"
    )
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_customer_type_role "
        "CHECK ((role = 'customer' AND customer_type IS NOT NULL) "
        "OR (role != 'customer' AND customer_type IS NULL))"
    )


def downgrade():
    op.execute("ALTER TABLE users DROP CONSTRAINT ck_users_customer_type_role")
    op.execute("ALTER TABLE users DROP CONSTRAINT ck_users_customer_type")
    op.drop_column("users", "customer_type")
