from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Order, OrderItem


class OrderNotFoundError(Exception):
    """Raised when an order does not exist or is not owned by the caller."""


def _order_item_out(item: OrderItem) -> dict:
    return {
        "id": str(item.id),
        "product_name": item.product_name,
        "sku": item.sku,
        "quantity": item.quantity,
        "unit_price": str(item.unit_price),
        "line_total": str(item.line_total),
        "currency": item.currency,
    }


def _order_summary(order: Order) -> dict:
    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "status": order.status,
        "amount": str(order.amount),
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
    }


def list_orders_for_user(
    session: Session, tenant_id: UUID, user_id: UUID, limit: int = 20, offset: int = 0
) -> list[dict]:
    rows = session.scalars(
        select(Order)
        .where(Order.tenant_id == tenant_id, Order.customer_id == user_id)
        .order_by(Order.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_order_summary(o) for o in rows]


def get_order_for_user(
    session: Session, tenant_id: UUID, user_id: UUID, order_id: UUID
) -> dict:
    order = session.scalars(
        select(Order).where(
            Order.tenant_id == tenant_id,
            Order.id == order_id,
            Order.customer_id == user_id,
        )
    ).first()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found")

    items = session.scalars(
        select(OrderItem)
        .where(OrderItem.tenant_id == tenant_id, OrderItem.order_id == order.id)
        .order_by(OrderItem.created_at)
    ).all()

    out = _order_summary(order)
    out["items"] = [_order_item_out(i) for i in items]
    return out


def get_order_by_id(session: Session, tenant_id: UUID, order_id: UUID) -> dict:
    """Tenant-scoped order lookup without ownership check (agent/admin use)."""
    order = session.scalars(
        select(Order).where(
            Order.tenant_id == tenant_id,
            Order.id == order_id,
        )
    ).first()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found")

    items = session.scalars(
        select(OrderItem)
        .where(OrderItem.tenant_id == tenant_id, OrderItem.order_id == order.id)
        .order_by(OrderItem.created_at)
    ).all()

    out = _order_summary(order)
    out["items"] = [_order_item_out(i) for i in items]
    return out


def find_order_by_number(
    session: Session,
    tenant_id: UUID,
    order_number: str,
    user_id: UUID | None = None,
) -> Order | None:
    """Find an order by number. If user_id is given, enforce ownership."""
    query = select(Order).where(
        Order.tenant_id == tenant_id,
        Order.order_number == order_number,
    )
    if user_id is not None:
        query = query.where(Order.customer_id == user_id)
    return session.scalars(query).first()
