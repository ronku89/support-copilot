from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Order, Shipment, ShipmentEvent, ShipmentItem


class ShipmentNotFoundError(Exception):
    """Raised when a shipment does not exist or is not accessible to the caller."""


def _shipment_item_out(si: ShipmentItem) -> dict:
    return {
        "id": str(si.id),
        "order_item_id": str(si.order_item_id),
        "shipped_quantity": si.shipped_quantity,
        "delivered_quantity": si.delivered_quantity,
    }


def _shipment_event_out(ev: ShipmentEvent) -> dict:
    return {
        "id": str(ev.id),
        "event_type": ev.event_type,
        "description": ev.description,
        "location": ev.location,
        "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
    }


def _shipment_out(shipment: Shipment) -> dict:
    return {
        "id": str(shipment.id),
        "order_id": str(shipment.order_id),
        "carrier": shipment.carrier,
        "tracking_number": shipment.tracking_number,
        "status": shipment.status,
        "shipped_at": shipment.shipped_at.isoformat() if shipment.shipped_at else None,
        "estimated_delivery_at": shipment.estimated_delivery_at.isoformat()
        if shipment.estimated_delivery_at
        else None,
        "delivered_at": shipment.delivered_at.isoformat()
        if shipment.delivered_at
        else None,
    }


def _owned_shipment(
    session: Session, tenant_id: UUID, user_id: UUID, shipment_id: UUID
) -> Shipment:
    """Fetch a shipment only if the caller owns the parent order."""
    shipment = session.scalars(
        select(Shipment)
        .join(Order, (Order.tenant_id == Shipment.tenant_id) & (Order.id == Shipment.order_id))
        .where(
            Shipment.tenant_id == tenant_id,
            Shipment.id == shipment_id,
            Order.customer_id == user_id,
        )
    ).first()
    if shipment is None:
        raise ShipmentNotFoundError(f"Shipment {shipment_id} not found")
    return shipment


def list_shipments_for_order(
    session: Session, tenant_id: UUID, user_id: UUID, order_id: UUID
) -> list[dict]:
    order = session.scalars(
        select(Order).where(
            Order.tenant_id == tenant_id,
            Order.id == order_id,
            Order.customer_id == user_id,
        )
    ).first()
    if order is None:
        raise ShipmentNotFoundError(f"Order {order_id} not found")

    rows = session.scalars(
        select(Shipment)
        .where(Shipment.tenant_id == tenant_id, Shipment.order_id == order_id)
        .order_by(Shipment.created_at)
    ).all()
    return [_shipment_out(s) for s in rows]


def get_shipment_for_user(
    session: Session, tenant_id: UUID, user_id: UUID, shipment_id: UUID
) -> dict:
    shipment = _owned_shipment(session, tenant_id, user_id, shipment_id)

    items = session.scalars(
        select(ShipmentItem)
        .where(
            ShipmentItem.tenant_id == tenant_id,
            ShipmentItem.shipment_id == shipment.id,
        )
        .order_by(ShipmentItem.created_at)
    ).all()

    out = _shipment_out(shipment)
    out["items"] = [_shipment_item_out(i) for i in items]
    return out


def get_shipment_events_for_user(
    session: Session, tenant_id: UUID, user_id: UUID, shipment_id: UUID
) -> list[dict]:
    shipment = _owned_shipment(session, tenant_id, user_id, shipment_id)
    rows = session.scalars(
        select(ShipmentEvent)
        .where(
            ShipmentEvent.tenant_id == tenant_id,
            ShipmentEvent.shipment_id == shipment.id,
        )
        .order_by(ShipmentEvent.occurred_at)
    ).all()
    return [_shipment_event_out(e) for e in rows]


def find_shipment_by_tracking(
    session: Session, tenant_id: UUID, user_id: UUID, tracking_number: str
) -> dict:
    shipment = session.scalars(
        select(Shipment)
        .join(Order, (Order.tenant_id == Shipment.tenant_id) & (Order.id == Shipment.order_id))
        .where(
            Shipment.tenant_id == tenant_id,
            Shipment.tracking_number == tracking_number,
            Order.customer_id == user_id,
        )
    ).first()
    if shipment is None:
        raise ShipmentNotFoundError(f"Tracking {tracking_number} not found")

    events = session.scalars(
        select(ShipmentEvent)
        .where(
            ShipmentEvent.tenant_id == tenant_id,
            ShipmentEvent.shipment_id == shipment.id,
        )
        .order_by(ShipmentEvent.occurred_at)
    ).all()

    out = _shipment_out(shipment)
    out["events"] = [_shipment_event_out(e) for e in events]
    return out


def list_shipments_by_order_id(
    session: Session, tenant_id: UUID, order_id: UUID
) -> list[dict]:
    """Tenant-scoped shipment list without ownership check (agent/admin use)."""
    rows = session.scalars(
        select(Shipment)
        .where(Shipment.tenant_id == tenant_id, Shipment.order_id == order_id)
        .order_by(Shipment.created_at)
    ).all()
    return [_shipment_out(s) for s in rows]


def get_shipment_by_id(
    session: Session, tenant_id: UUID, shipment_id: UUID
) -> dict:
    """Tenant-scoped shipment detail without ownership check (agent/admin use)."""
    shipment = session.scalars(
        select(Shipment).where(
            Shipment.tenant_id == tenant_id,
            Shipment.id == shipment_id,
        )
    ).first()
    if shipment is None:
        raise ShipmentNotFoundError(f"Shipment {shipment_id} not found")

    items = session.scalars(
        select(ShipmentItem)
        .where(
            ShipmentItem.tenant_id == tenant_id,
            ShipmentItem.shipment_id == shipment.id,
        )
        .order_by(ShipmentItem.created_at)
    ).all()

    out = _shipment_out(shipment)
    out["items"] = [_shipment_item_out(i) for i in items]
    return out


def find_shipment_by_tracking_any(
    session: Session, tenant_id: UUID, tracking_number: str
) -> dict:
    """Tenant-scoped tracking lookup without ownership check (agent/admin use)."""
    shipment = session.scalars(
        select(Shipment).where(
            Shipment.tenant_id == tenant_id,
            Shipment.tracking_number == tracking_number,
        )
    ).first()
    if shipment is None:
        raise ShipmentNotFoundError(f"Tracking {tracking_number} not found")

    events = session.scalars(
        select(ShipmentEvent)
        .where(
            ShipmentEvent.tenant_id == tenant_id,
            ShipmentEvent.shipment_id == shipment.id,
        )
        .order_by(ShipmentEvent.occurred_at)
    ).all()

    out = _shipment_out(shipment)
    out["events"] = [_shipment_event_out(e) for e in events]
    return out
