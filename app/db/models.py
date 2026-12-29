import uuid
from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint, Computed, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, MetaData, Numeric, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class Row:
    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())


class TenantRow(Row):
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id"))


def same_tenant_fk(column: str, parent: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", column], [f"{parent}.tenant_id", f"{parent}.id"])


class Tenant(Row, Base):
    __tablename__ = "tenants"
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    refund_window_days: Mapped[int] = mapped_column(
        default=7, server_default=text("7")
    )
    __table_args__ = (
        CheckConstraint(
            "refund_window_days BETWEEN 1 AND 365",
            name="refund_window_days",
        ),
    )


class User(TenantRow, Base):
    __tablename__ = "users"
    email: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str]
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "email"),
        CheckConstraint("role in ('customer','support_agent','admin')", name="role"),
    )


class Order(TenantRow, Base):
    __tablename__ = "orders"
    customer_id: Mapped[uuid.UUID]
    order_number: Mapped[str]
    status: Mapped[str]
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "order_number"),
        same_tenant_fk("customer_id", "users"),
    )


class Document(TenantRow, Base):
    __tablename__ = "documents"
    title: Mapped[str]
    content_hash: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="pending")
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "content_hash"),
    )


class Chunk(TenantRow, Base):
    __tablename__ = "chunks"
    document_id: Mapped[uuid.UUID]
    chunk_index: Mapped[int]
    page: Mapped[int | None]
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(768))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', content)", persisted=True))
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index"),
        same_tenant_fk("document_id", "documents"),
        Index("ix_chunks_embedding", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
        Index("ix_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )


class Conversation(TenantRow, Base):
    __tablename__ = "conversations"
    user_id: Mapped[uuid.UUID]
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        same_tenant_fk("user_id", "users"),
    )


class Message(TenantRow, Base):
    __tablename__ = "messages"
    conversation_id: Mapped[uuid.UUID]
    role: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list | None] = mapped_column(JSONB)
    __table_args__ = (same_tenant_fk("conversation_id", "conversations"),)


class RefundRequest(TenantRow, Base):
    __tablename__ = "refund_requests"
    order_id: Mapped[uuid.UUID]
    requested_by: Mapped[uuid.UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(server_default="pending")
    reviewed_by: Mapped[uuid.UUID | None]
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    thread_id: Mapped[str | None]
    __table_args__ = (
        same_tenant_fk("order_id", "orders"),
        same_tenant_fk("requested_by", "users"),
        same_tenant_fk("reviewed_by", "users"),
        Index("uq_refund_active", "order_id", unique=True,
              postgresql_where=text("status in ('pending', 'approved')")),
        CheckConstraint("status in ('pending','approved','rejected')", name="status"),
    )


class AuditLog(TenantRow, Base):
    __tablename__ = "audit_logs"
    user_id: Mapped[uuid.UUID | None]
    action: Mapped[str]
    details: Mapped[dict | None] = mapped_column(JSONB)
    __table_args__ = (same_tenant_fk("user_id", "users"),)



