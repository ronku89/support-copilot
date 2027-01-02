from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CaseMessage,
    Customer,
    Order,
    OrderItem,
    RefundRequest,
    Shipment,
    ShipmentEvent,
    SupportCase,
    User,
)
from app.guardrails import redact


class CaseWorkspaceNotFoundError(Exception):
    """Raised when a case or its workspace is not accessible."""


def get_case_workspace(session: Session, tenant_id: UUID, case_id: UUID) -> dict:
    case = session.scalars(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.id == case_id,
        )
    ).first()

    if case is None:
        raise CaseWorkspaceNotFoundError("Support case not found.")

    customer = session.scalars(
        select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.id == case.customer_id,
        )
    ).first()

    customer_accounts = []
    if customer is not None:
        account_rows = session.scalars(
            select(User)
            .where(
                User.tenant_id == tenant_id,
                User.customer_id == customer.id,
                User.role == "customer",
            )
            .order_by(User.email)
        ).all()

        customer_accounts = [
            {
                "id": str(account.id),
                "email": account.email,
                "is_active": account.is_active,
            }
            for account in account_rows
        ]

    order = None
    items = []
    shipments = []
    refund = None

    if case.order_id is not None:
        order = session.scalars(
            select(Order).where(
                Order.tenant_id == tenant_id,
                Order.id == case.order_id,
                Order.customer_id == case.customer_id,
            )
        ).first()

        if order is not None:
            item_rows = session.scalars(
                select(OrderItem)
                .where(
                    OrderItem.tenant_id == tenant_id,
                    OrderItem.order_id == order.id,
                )
                .order_by(OrderItem.id)
            ).all()

            items = [
                {
                    "id": str(item.id),
                    "product_name": item.product_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "unit_price": str(item.unit_price),
                    "line_total": str(item.line_total),
                    "currency": item.currency,
                }
                for item in item_rows
            ]

            shipment_rows = session.scalars(
                select(Shipment)
                .where(
                    Shipment.tenant_id == tenant_id,
                    Shipment.order_id == order.id,
                )
                .order_by(Shipment.created_at)
            ).all()

            for shipment in shipment_rows:
                event_rows = session.scalars(
                    select(ShipmentEvent)
                    .where(
                        ShipmentEvent.tenant_id == tenant_id,
                        ShipmentEvent.shipment_id == shipment.id,
                    )
                    .order_by(ShipmentEvent.occurred_at, ShipmentEvent.id)
                ).all()

                shipments.append({
                    "id": str(shipment.id),
                    "carrier": shipment.carrier,
                    "tracking_number": shipment.tracking_number,
                    "status": shipment.status,
                    "shipped_at": shipment.shipped_at.isoformat() if shipment.shipped_at else None,
                    "estimated_delivery_at": shipment.estimated_delivery_at.isoformat() if shipment.estimated_delivery_at else None,
                    "delivered_at": shipment.delivered_at.isoformat() if shipment.delivered_at else None,
                    "events": [
                        {
                            "event_type": event.event_type,
                            "description": event.description,
                            "location": event.location,
                            "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
                        }
                        for event in event_rows
                    ],
                })

            refund_request = session.scalars(
                select(RefundRequest)
                .where(
                    RefundRequest.tenant_id == tenant_id,
                    RefundRequest.order_id == order.id,
                )
                .order_by(RefundRequest.created_at.desc(), RefundRequest.id.desc())
                .limit(1)
            ).first()

            if refund_request is not None:
                refund = {
                    "id": str(refund_request.id),
                    "amount": str(refund_request.amount),
                    "reason": redact(refund_request.reason),
                    "status": refund_request.status,
                    "reviewed_at": refund_request.reviewed_at.isoformat() if refund_request.reviewed_at else None,
                }

    message_rows = session.scalars(
        select(CaseMessage)
        .where(
            CaseMessage.tenant_id == tenant_id,
            CaseMessage.case_id == case.id,
        )
        .order_by(CaseMessage.created_at, CaseMessage.id)
    ).all()

    messages = [
        {
            "id": str(message.id),
            "sender_id": str(message.sender_id),
            "sender_role": message.sender_role,
            "body": redact(message.body),
            "is_internal": message.is_internal,
            "created_at": message.created_at.isoformat() if message.created_at else None,
        }
        for message in message_rows
    ]

    return {
        "id": str(case.id),
        "case_number": case.case_number,
        "subject": case.subject,
        "description": case.description,
        "status": case.status,
        "priority": case.priority,
        "assigned_to": str(case.assigned_to) if case.assigned_to else None,
        "created_at": case.created_at.isoformat() if case.created_at else None,
        "updated_at": case.updated_at.isoformat() if case.updated_at else None,
        "resolved_at": case.resolved_at.isoformat() if case.resolved_at else None,
        "customer": {
            "id": str(customer.id),
            "customer_number": customer.customer_number,
            "display_name": customer.display_name,
            "customer_type": customer.customer_type,
            "accounts": customer_accounts,
        } if customer else None,
        "order": {
            "id": str(order.id),
            "order_number": order.order_number,
            "status": order.status,
            "amount": str(order.amount),
            "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
            "items": items,
        } if order else None,
        "shipments": shipments,
        "refund": refund,
        "messages": messages,
    }
