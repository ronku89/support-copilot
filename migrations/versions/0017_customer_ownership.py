"""Move customer-owned records from login users to customers."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade():
    # Validate every legacy owner before changing any constraints or data.
    checks = (
        (
            "orders",
            """
            SELECT COUNT(*)
            FROM orders AS o
            LEFT JOIN users AS u
              ON u.tenant_id = o.tenant_id AND u.id = o.customer_id
            WHERE u.id IS NULL
               OR u.role <> 'customer'
               OR u.customer_id IS NULL
            """,
        ),
        (
            "support_cases",
            """
            SELECT COUNT(*)
            FROM support_cases AS s
            LEFT JOIN users AS u
              ON u.tenant_id = s.tenant_id AND u.id = s.customer_id
            WHERE u.id IS NULL
               OR u.role <> 'customer'
               OR u.customer_id IS NULL
            """,
        ),
        (
            "case_order_customer_mismatches",
            """
            SELECT COUNT(*)
            FROM support_cases AS s
            JOIN orders AS o
              ON o.tenant_id = s.tenant_id
             AND o.id = s.order_id
            JOIN users AS case_user
              ON case_user.tenant_id = s.tenant_id
             AND case_user.id = s.customer_id
            JOIN users AS order_user
              ON order_user.tenant_id = o.tenant_id
             AND order_user.id = o.customer_id
            WHERE case_user.customer_id <> order_user.customer_id
            """,
        ),
        (
            "conversations",
            """
            SELECT COUNT(*)
            FROM conversations AS c
            LEFT JOIN users AS u
              ON u.tenant_id = c.tenant_id AND u.id = c.user_id
            WHERE u.id IS NULL
               OR u.role <> 'customer'
               OR u.customer_id IS NULL
            """,
        ),
    )

    connection = op.get_bind()
    for table_name, query in checks:
        invalid = connection.execute(sa.text(query)).scalar_one()
        if invalid:
            raise RuntimeError(
                f"Migration 0017 stopped: {invalid} {table_name} rows "
                "do not have a valid linked customer account."
            )

    # Remove old ownership constraints before changing the referenced IDs.
    op.drop_constraint(
        "fk_orders_tenant_id_customer_id_users",
        "orders",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_support_cases_tenant_id_customer_id_users",
        "support_cases",
        type_="foreignkey",
    )

    # Reparent orders and support cases through each login user's
    # already-backfilled business customer identity.
    op.execute("""
        UPDATE orders AS o
        SET customer_id = u.customer_id
        FROM users AS u
        WHERE u.tenant_id = o.tenant_id
          AND u.id = o.customer_id
    """)
    op.execute("""
        UPDATE support_cases AS s
        SET customer_id = u.customer_id
        FROM users AS u
        WHERE u.tenant_id = s.tenant_id
          AND u.id = s.customer_id
    """)

    op.create_foreign_key(
        "fk_orders_tenant_id_customer_id_customers",
        "orders",
        "customers",
        ["tenant_id", "customer_id"],
        ["tenant_id", "id"],
    )
    op.create_foreign_key(
        "fk_support_cases_tenant_id_customer_id_customers",
        "support_cases",
        "customers",
        ["tenant_id", "customer_id"],
        ["tenant_id", "id"],
    )

    # Enforce that a linked order belongs to the same customer as its case.
    op.create_unique_constraint(
        "uq_orders_tenant_id_id_customer_id",
        "orders",
        ["tenant_id", "id", "customer_id"],
    )
    op.drop_constraint(
        "fk_support_cases_tenant_id_order_id_orders",
        "support_cases",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_support_cases_tenant_order_customer_orders",
        "support_cases",
        "orders",
        ["tenant_id", "order_id", "customer_id"],
        ["tenant_id", "id", "customer_id"],
    )

    # Preserve the original conversation creator separately.
    op.add_column(
        "conversations",
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.alter_column(
        "conversations",
        "user_id",
        new_column_name="created_by_user_id",
    )
    op.drop_constraint(
        "fk_conversations_tenant_id_user_id_users",
        "conversations",
        type_="foreignkey",
    )

    op.execute("""
        UPDATE conversations AS c
        SET customer_id = u.customer_id
        FROM users AS u
        WHERE u.tenant_id = c.tenant_id
          AND u.id = c.created_by_user_id
    """)

    # Fail safely instead of assigning incorrect ownership.
    missing = op.get_bind().execute(sa.text("""
        SELECT COUNT(*)
        FROM conversations
        WHERE customer_id IS NULL
    """)).scalar_one()

    if missing:
        raise RuntimeError(
            f"Migration 0017 stopped: {missing} conversations have no "
            "linked customer. Resolve their customer context before retrying."
        )

    op.alter_column(
        "conversations",
        "customer_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )

    op.create_foreign_key(
        "fk_conversations_tenant_id_customer_id_customers",
        "conversations",
        "customers",
        ["tenant_id", "customer_id"],
        ["tenant_id", "id"],
    )
    op.create_foreign_key(
        "fk_conversations_tenant_id_created_by_user_id_users",
        "conversations",
        "users",
        ["tenant_id", "created_by_user_id"],
        ["tenant_id", "id"],
    )

    # Indexes for customer ownership and conversation creator lookups.
    op.create_index(
        "ix_orders_tenant_customer",
        "orders",
        ["tenant_id", "customer_id"],
    )
    op.create_index(
        "ix_support_cases_tenant_customer",
        "support_cases",
        ["tenant_id", "customer_id"],
    )
    op.create_index(
        "ix_conversations_tenant_customer",
        "conversations",
        ["tenant_id", "customer_id"],
    )
    op.create_index(
        "ix_conversations_tenant_creator",
        "conversations",
        ["tenant_id", "created_by_user_id"],
    )


def downgrade():
    raise RuntimeError(
        "Migration 0017 cannot be safely downgraded automatically: "
        "multiple login users may share one customer identity. "
        "A reviewed ownership remapping is required."
    )
