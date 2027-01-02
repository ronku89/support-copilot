import uuid
from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint, Computed, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, MetaData, Numeric, Text, UniqueConstraint, func, text,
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
    refund_agent_limit: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("500.00"), server_default=text("500.00")
    )
    __table_args__ = (
        CheckConstraint(
            "refund_window_days BETWEEN 1 AND 365",
            name="refund_window_days",
        ),
        CheckConstraint(
            "refund_agent_limit >= 0",
            name="refund_agent_limit_nonnegative",
        ),
    )


class Customer(TenantRow, Base):
    """Business-level customer identity shared by linked login accounts."""
    __tablename__ = "customers"

    customer_number: Mapped[str]
    display_name: Mapped[str | None]
    customer_type: Mapped[str]

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "customer_number"),
        CheckConstraint(
            "customer_type IN ('retail', 'wholesale')",
            name="customer_type",
        ),
    )


class User(TenantRow, Base):
    __tablename__ = "users"
    email: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str]
    customer_type: Mapped[str | None]
    customer_id: Mapped[uuid.UUID | None]
    is_active: Mapped[bool] = mapped_column(
        server_default=text("true"),
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "email"),
        same_tenant_fk("customer_id", "customers"),
        CheckConstraint(
            "role in ('customer','support_agent','support_lead','admin')",
            name="role",
        ),
        CheckConstraint(
            "customer_type IS NULL OR customer_type IN ('retail','wholesale')",
            name="customer_type",
        ),
        CheckConstraint(
            "(role = 'customer' AND customer_type IS NOT NULL) "
            "OR (role != 'customer' AND customer_type IS NULL)",
            name="customer_type_role",
        ),
    )


class Order(TenantRow, Base):
    __tablename__ = "orders"
    customer_id: Mapped[uuid.UUID]
    order_number: Mapped[str]
    channel: Mapped[str] = mapped_column(server_default="online")
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("locations.id"))
    status: Mapped[str]
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint(
            "tenant_id", "id", "customer_id",
            name="uq_orders_tenant_id_id_customer_id",
        ),
        UniqueConstraint("tenant_id", "order_number"),
        same_tenant_fk("customer_id", "customers"),
        Index("ix_orders_tenant_customer", "tenant_id", "customer_id"),
    )


class OrderItem(TenantRow, Base):
    """Snapshot of a product purchased in an order."""
    __tablename__ = "order_items"
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"))

    order_id: Mapped[uuid.UUID]
    product_name: Mapped[str]
    sku: Mapped[str | None]
    quantity: Mapped[int]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(server_default="USD")

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "order_id", "id"),
        same_tenant_fk("order_id", "orders"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_nonnegative"),
        CheckConstraint("line_total >= 0", name="line_total_nonnegative"),
    )


class Shipment(TenantRow, Base):
    """A shipment associated with an order."""
    __tablename__ = "shipments"

    order_id: Mapped[uuid.UUID]
    carrier: Mapped[str | None]
    tracking_number: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="pending")
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimated_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "order_id", "id"),
        same_tenant_fk("order_id", "orders"),
        CheckConstraint(
            "status in ('pending','shipped','in_transit','delivered',"
            "'exception','cancelled')",
            name="status",
        ),
    )


class ShipmentItem(TenantRow, Base):
    """Connects shipped quantities to individual order items."""
    __tablename__ = "shipment_items"

    order_id: Mapped[uuid.UUID]
    shipment_id: Mapped[uuid.UUID]
    order_item_id: Mapped[uuid.UUID]
    shipped_quantity: Mapped[int]
    delivered_quantity: Mapped[int] = mapped_column(
        Integer, server_default=text("0")
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "shipment_id", "order_item_id"),
        ForeignKeyConstraint(
            ["tenant_id", "order_id", "shipment_id"],
            ["shipments.tenant_id", "shipments.order_id", "shipments.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id", "order_item_id"],
            ["order_items.tenant_id", "order_items.order_id", "order_items.id"],
        ),
        CheckConstraint("shipped_quantity > 0", name="shipped_quantity_positive"),
        CheckConstraint(
            "delivered_quantity >= 0 AND delivered_quantity <= shipped_quantity",
            name="delivered_quantity_valid",
        ),
    )


class ShipmentEvent(TenantRow, Base):
    """Tracking history for a shipment."""
    __tablename__ = "shipment_events"

    shipment_id: Mapped[uuid.UUID]
    event_type: Mapped[str]
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None]
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        same_tenant_fk("shipment_id", "shipments"),
        Index("ix_shipment_events_tenant_shipment_time",
              "tenant_id", "shipment_id", "occurred_at"),
    )


class Document(TenantRow, Base):
    __tablename__ = "documents"
    title: Mapped[str]
    content_hash: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="pending")
    visibility: Mapped[str] = mapped_column(server_default="internal")
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "content_hash"),
        CheckConstraint("visibility in ('public','internal')", name="visibility"),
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
    customer_id: Mapped[uuid.UUID]
    created_by_user_id: Mapped[uuid.UUID]
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        same_tenant_fk("customer_id", "customers"),
        same_tenant_fk("created_by_user_id", "users"),
        Index("ix_conversations_tenant_customer", "tenant_id", "customer_id"),
        Index(
            "ix_conversations_tenant_creator",
            "tenant_id",
            "created_by_user_id",
        ),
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


class SupportCase(TenantRow, Base):
    __tablename__ = "support_cases"

    case_number: Mapped[str]
    customer_id: Mapped[uuid.UUID]
    order_id: Mapped[uuid.UUID | None]
    subject: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(server_default="open")
    priority: Mapped[str] = mapped_column(server_default="normal")
    assigned_to: Mapped[uuid.UUID | None]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        same_tenant_fk("customer_id", "customers"),
        ForeignKeyConstraint(
            ["tenant_id", "order_id", "customer_id"],
            ["orders.tenant_id", "orders.id", "orders.customer_id"],
            name="fk_support_cases_tenant_order_customer_orders",
        ),
        same_tenant_fk("assigned_to", "users"),
        Index("ix_support_cases_tenant_customer", "tenant_id", "customer_id"),
        UniqueConstraint("tenant_id", "case_number"),
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint(
            "status in ('open','in_progress','resolved','closed')",
            name="status",
        ),
        CheckConstraint(
            "priority in ('low','normal','high','urgent')",
            name="priority",
        ),
    )

class AuditLog(TenantRow, Base):
    __tablename__ = "audit_logs"
    user_id: Mapped[uuid.UUID | None]
    action: Mapped[str]
    details: Mapped[dict | None] = mapped_column(JSONB)
    __table_args__ = (same_tenant_fk("user_id", "users"),)

class Category(TenantRow, Base):
    __tablename__ = "categories"
    name: Mapped[str]
    slug: Mapped[str]
    parent_id: Mapped[uuid.UUID | None]
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        UniqueConstraint("tenant_id", "id"),
        same_tenant_fk("parent_id", "categories"),
    )


class Brand(TenantRow, Base):
    __tablename__ = "brands"
    name: Mapped[str]
    slug: Mapped[str]
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        UniqueConstraint("tenant_id", "id"),
    )


class Location(TenantRow, Base):
    __tablename__ = "locations"
    name: Mapped[str]
    kind: Mapped[str]
    city: Mapped[str]
    state: Mapped[str]
    country: Mapped[str] = mapped_column(server_default="US")
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("kind in ('warehouse','store')", name="kind"),
    )


class Product(TenantRow, Base):
    __tablename__ = "products"
    sku: Mapped[str]
    name: Mapped[str]
    brand_id: Mapped[uuid.UUID | None]
    category_id: Mapped[uuid.UUID]
    description: Mapped[str | None] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(server_default="USD")
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku"),
        UniqueConstraint("tenant_id", "id"),
        same_tenant_fk("brand_id", "brands"),
        same_tenant_fk("category_id", "categories"),
        CheckConstraint("unit_price >= 0", name="unit_price_nonnegative"),
    )


class Inventory(TenantRow, Base):
    __tablename__ = "inventory"
    product_id: Mapped[uuid.UUID]
    location_id: Mapped[uuid.UUID]
    quantity: Mapped[int]
    __table_args__ = (
        UniqueConstraint("tenant_id", "product_id", "location_id"),
        same_tenant_fk("product_id", "products"),
        same_tenant_fk("location_id", "locations"),
        CheckConstraint("quantity >= 0", name="quantity_nonnegative"),
    )


class Payment(TenantRow, Base):
    __tablename__ = "payments"
    order_id: Mapped[uuid.UUID]
    method: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(server_default="USD")
    status: Mapped[str]
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        same_tenant_fk("order_id", "orders"),
        CheckConstraint(
            "method in ('card','upi','paypal','store_credit','net30')",
            name="method",
        ),
        CheckConstraint(
            "status in ('succeeded','pending','failed','refunded')",
            name="status",
        ),
        CheckConstraint("amount >= 0", name="amount_nonnegative"),
    )


class CaseMessage(TenantRow, Base):
    __tablename__ = "case_messages"
    case_id: Mapped[uuid.UUID]
    sender_id: Mapped[uuid.UUID]
    sender_role: Mapped[str]
    body: Mapped[str] = mapped_column(Text)
    is_internal: Mapped[bool] = mapped_column(server_default=text("false"))
    __table_args__ = (
        same_tenant_fk("case_id", "support_cases"),
        same_tenant_fk("sender_id", "users"),
        Index("ix_case_messages_tenant_case_time", "tenant_id", "case_id", "created_at"),
    )
