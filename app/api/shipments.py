from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import require_role
from app.db.models import User
from app.db.session import tenant_session
from app.services import shipments as shipments_service

router = APIRouter(tags=["shipments"])
customer_only = require_role("customer")


class ShipmentItemOut(BaseModel):
    id: UUID
    order_item_id: UUID
    shipped_quantity: int
    delivered_quantity: int


class ShipmentEventOut(BaseModel):
    id: UUID
    event_type: str
    description: str | None
    location: str | None
    occurred_at: str | None


class ShipmentOut(BaseModel):
    id: UUID
    order_id: UUID
    carrier: str | None
    tracking_number: str | None
    status: str
    shipped_at: str | None
    estimated_delivery_at: str | None
    delivered_at: str | None


class ShipmentDetailOut(ShipmentOut):
    items: list[ShipmentItemOut]


class TrackingOut(ShipmentOut):
    events: list[ShipmentEventOut]


@router.get("/orders/{order_id}/shipments", response_model=list[ShipmentOut])
def list_order_shipments(order_id: UUID, user: User = Depends(customer_only)):
    with tenant_session(user.tenant_id) as session:
        try:
            return shipments_service.list_shipments_for_order(
                session, user.tenant_id, user.customer_id, order_id
            )
        except shipments_service.ShipmentNotFoundError:
            raise HTTPException(404, "Order not found")


@router.get("/shipments/track/{tracking_number}", response_model=TrackingOut)
def track_shipment(tracking_number: str, user: User = Depends(customer_only)):
    with tenant_session(user.tenant_id) as session:
        try:
            return shipments_service.find_shipment_by_tracking(
                session, user.tenant_id, user.customer_id, tracking_number
            )
        except shipments_service.ShipmentNotFoundError:
            raise HTTPException(404, "Shipment not found")


@router.get("/shipments/{shipment_id}", response_model=ShipmentDetailOut)
def get_shipment(shipment_id: UUID, user: User = Depends(customer_only)):
    with tenant_session(user.tenant_id) as session:
        try:
            return shipments_service.get_shipment_for_user(
                session, user.tenant_id, user.customer_id, shipment_id
            )
        except shipments_service.ShipmentNotFoundError:
            raise HTTPException(404, "Shipment not found")


@router.get("/shipments/{shipment_id}/events", response_model=list[ShipmentEventOut])
def get_shipment_events(shipment_id: UUID, user: User = Depends(customer_only)):
    with tenant_session(user.tenant_id) as session:
        try:
            return shipments_service.get_shipment_events_for_user(
                session, user.tenant_id, user.customer_id, shipment_id
            )
        except shipments_service.ShipmentNotFoundError:
            raise HTTPException(404, "Shipment not found")
