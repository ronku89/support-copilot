"""documents.visibility -- public/internal for retrieval filtering

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column("visibility", sa.String(), nullable=False, server_default="internal"),
    )
    op.execute(
        "ALTER TABLE documents ADD CONSTRAINT ck_documents_visibility "
        "CHECK (visibility IN ('public','internal'))"
    )


def downgrade():
    op.execute("ALTER TABLE documents DROP CONSTRAINT ck_documents_visibility")
    op.drop_column("documents", "visibility")
