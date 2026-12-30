from alembic import op

revision = "0010"
down_revision = "15a20eb7b8c2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_chunks_tenant_id",
        "chunks",
        ["tenant_id"],
        unique=False,
    )


def downgrade():
    op.drop_index("ix_chunks_tenant_id", table_name="chunks")
