import json
from datetime import timedelta, timezone

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AuditLog, OrderItem, RefundRequest, SupportCase, Tenant
from app.db.session import tenant_session
from app.guardrails import redact
from app.services import cases as cases_service
from app.services import orders as orders_service
from app.services import shipments as shipments_service
from app.core import clock


def build_support_tools(user):
    tenant_id = user.tenant_id
    user_id = user.id
    customer_id = user.customer_id
    role = user.role

    if role not in {"customer", "support_agent", "admin"}:
        raise PermissionError("Unsupported user role.")

    @tool
    def lookup_order(order_number: str) -> str:
        """Look up an order's status, amount, items, and shipments."""
        with tenant_session(tenant_id) as session:
            ownership_user_id = customer_id if role == "customer" else None
            order = orders_service.find_order_by_number(
                session, tenant_id, order_number, customer_id=ownership_user_id
            )

            if not order:
                return json.dumps({
                    "found": False,
                    "message": "Order not found."
                })

            items = session.scalars(
                select(OrderItem)
                .where(
                    OrderItem.tenant_id == tenant_id,
                    OrderItem.order_id == order.id,
                )
                .order_by(OrderItem.created_at)
            ).all()

            shipments = shipments_service.list_shipments_by_order_id(
                session, tenant_id, order.id
            )

            return redact(json.dumps({
                "found": True,
                "order_number": order.order_number,
                "status": order.status,
                "amount": str(order.amount),
                "delivered_at": order.delivered_at.isoformat()
                if order.delivered_at
                else None,
                "items": [
                    {
                        "product_name": i.product_name,
                        "sku": i.sku,
                        "quantity": i.quantity,
                    }
                    for i in items
                ],
                "shipments": [
                    {
                        "tracking_number": s["tracking_number"],
                        "carrier": s["carrier"],
                        "status": s["status"],
                        "estimated_delivery_at": s["estimated_delivery_at"],
                        "delivered_at": s["delivered_at"],
                    }
                    for s in shipments
                ],
            }))

    @tool
    def get_tracking_history(tracking_number: str) -> str:
        """Get the shipment status and tracking events for a tracking number."""
        with tenant_session(tenant_id) as session:
            try:
                if role == "customer":
                    result = shipments_service.find_shipment_by_tracking(
                        session, tenant_id, customer_id, tracking_number
                    )
                else:
                    result = shipments_service.find_shipment_by_tracking_any(
                        session, tenant_id, tracking_number
                    )
            except shipments_service.ShipmentNotFoundError:
                return json.dumps({
                    "found": False,
                    "message": "Shipment not found."
                })

            return redact(json.dumps({
                "found": True,
                "tracking_number": result["tracking_number"],
                "carrier": result["carrier"],
                "status": result["status"],
                "estimated_delivery_at": result["estimated_delivery_at"],
                "delivered_at": result["delivered_at"],
                "events": result["events"],
            }))

    @tool
    def create_refund_request(order_number: str, reason: str) -> str:
        """Create a refund request for an eligible order. This does not execute a refund."""

        if role != "customer":
            return json.dumps({
                "created": False,
                "message": "Only customers can create refund requests."
            })
        reason = redact(reason.strip())

        if not reason or len(reason) > 500:
            return json.dumps({
                "created": False,
                "message": "Reason must contain 1 to 500 characters."
            })

        with tenant_session(tenant_id) as session:
            ownership_user_id = customer_id if role == "customer" else None
            order = orders_service.find_order_by_number(
                session, tenant_id, order_number, customer_id=ownership_user_id
            )

            if not order:
                return json.dumps({
                    "created": False,
                    "message": "Order not found."
                })

            if order.status.strip().lower() != "delivered":
                return json.dumps({
                    "created": False,
                    "message": "Refunds are only available for delivered orders."
                })

            if order.delivered_at is None:
                return json.dumps({
                    "created": False,
                    "message": "Delivery date is missing. Refund eligibility cannot be verified."
                })

            delivered_at = order.delivered_at
            if delivered_at.tzinfo is None:
                delivered_at = delivered_at.replace(tzinfo=timezone.utc)

            now = clock.now()

            if delivered_at > now:
                return json.dumps({
                    "created": False,
                    "message": "Delivery date is in the future."
                })

            tenant = session.get(Tenant, tenant_id)
            if tenant is None:
                return json.dumps({
                    "created": False,
                    "message": "Refund policy could not be loaded."
                })

            refund_window_days = tenant.refund_window_days
            deadline = delivered_at + timedelta(days=refund_window_days)

            if now > deadline:
                return json.dumps({
                    "created": False,
                    "message": (
                        f"Refund window expired. Requests must be made "
                        f"within {refund_window_days} days of delivery."
                    )
                })

            existing = session.scalar(
                select(RefundRequest.id).where(
                    RefundRequest.order_id == order.id,
                    RefundRequest.status.in_(["pending", "approved"])
                )
            )

            if existing:
                return json.dumps({
                    "created": False,
                    "message": "A refund request already exists for this order."
                })

            request = RefundRequest(
                tenant_id=tenant_id,
                order_id=order.id,
                requested_by=user_id,
                amount=order.amount,
                reason=reason,
            )

            try:
                with session.begin_nested():
                    session.add(request)
                    session.flush()
            except IntegrityError:
                return json.dumps({
                    "created": False,
                    "message": "A refund request already exists for this order."
                })

            session.add(AuditLog(
                tenant_id=tenant_id,
                user_id=user_id,
                action="refund.requested",
                details={
                    "refund_request_id": str(request.id),
                    "order_number": order_number,
                    "amount": str(order.amount),
                },
            ))

            return json.dumps({
                "created": True,
                "refund_request_id": str(request.id),
                "order_number": order_number,
                "amount": str(order.amount),
                "status": "pending",
                "message": "Refund request created. Human approval is required."
            })

    @tool
    def create_support_case(subject: str, description: str, order_number: str = "") -> str:
        """Create a support case for the authenticated customer. Optionally link an order."""
        if role != "customer":
            return json.dumps({
                "created": False,
                "message": "Only customers can create support cases."
            })

        subject = redact(subject.strip())
        description = redact(description.strip())

        if not subject or not description:
            return json.dumps({
                "created": False,
                "missing": True,
                "message": "Subject and description are required to create a case."
            })

        if len(subject) > 200 or len(description) > 2000:
            return json.dumps({
                "created": False,
                "message": "Subject must be 200 characters or fewer and description 2000 characters or fewer."
            })

        with tenant_session(tenant_id) as session:
            order_id = None
            order_number = order_number.strip()
            if order_number:
                order = orders_service.find_order_by_number(
                    session, tenant_id, order_number, customer_id=customer_id
                )
                if not order:
                    return json.dumps({
                        "created": False,
                        "message": "The selected order was not found."
                    })
                order_id = order.id

            existing = session.scalars(
                select(SupportCase).where(
                    SupportCase.tenant_id == tenant_id,
                    SupportCase.customer_id == customer_id,
                    SupportCase.subject == subject,
                    SupportCase.order_id == order_id,
                    SupportCase.status != "closed",
                )
            ).first()
            if existing is not None:
                return json.dumps({
                    "created": True,
                    "deduplicated": True,
                    "case_id": str(existing.id),
                    "case_number": existing.case_number,
                    "status": existing.status,
                    "message": f"Support case {existing.case_number} already exists.",
                })

            try:
                case = cases_service.create_case(
                    session, tenant_id, customer_id, user_id,
                    subject, description, order_id
                )
            except cases_service.CaseValidationError as e:
                return json.dumps({"created": False, "message": str(e)})

            return json.dumps({
                "created": True,
                "case_id": case["id"],
                "case_number": case["case_number"],
                "status": case["status"],
                "message": f"Support case {case['case_number']} created."
            })

    return [lookup_order, get_tracking_history, create_refund_request, create_support_case]
