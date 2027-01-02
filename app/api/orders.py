from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import require_role
from app.db.models import User
from app.db.session import tenant_session
from app.services import orders as orders_service

router = APIRouter(prefix="/orders", tags=["orders"])
customer_only = require_role("customer")


class OrderItemOut(BaseModel):
    id: UUID
    product_name: str
    sku: str | None
    quantity: int
    unit_price: str
    line_total: str
    currency: str


class OrderSummaryOut(BaseModel):
    id: UUID
    order_number: str
    status: str
    amount: str
    delivered_at: str | None
    created_at: str | None


class OrderOut(OrderSummaryOut):
    items: list[OrderItemOut]


@router.get("", response_model=list[OrderSummaryOut])
def list_my_orders(
    limit: int = 20,
    offset: int = 0,
    user: User = Depends(customer_only),
):
    limit = max(1, min(limit, 50))
    with tenant_session(user.tenant_id) as session:
        return orders_service.list_orders_for_user(
            session, user.tenant_id, user.customer_id, limit=limit, offset=offset
        )


@router.get("/{order_id}", response_model=OrderOut)
def get_my_order(order_id: UUID, user: User = Depends(customer_only)):
    with tenant_session(user.tenant_id) as session:
        try:
            return orders_service.get_order_for_user(
                session, user.tenant_id, user.customer_id, order_id
            )
        except orders_service.OrderNotFoundError:
            raise HTTPException(404, "Order not found")
