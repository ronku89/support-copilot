import json

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AuditLog, Order, RefundRequest
from app.db.session import tenant_session


def build_support_tools(user):
    tenant_id = user.tenant_id
    user_id = user.id
    role = user.role

    @tool
    def lookup_order(order_number: str) -> str:
        """Look up an order's status and amount using its order number."""
        with tenant_session(tenant_id) as session:
            query = select(Order).where(
                Order.order_number == order_number
            )

            if role == "customer":
                query = query.where(Order.customer_id == user_id)

            order = session.scalar(query)

            if not order:
                return json.dumps({
                    "found": False,
                    "message": "Order not found."
                })

            return json.dumps({
                "found": True,
                "order_number": order.order_number,
                "status": order.status,
                "amount": str(order.amount)
            })

    @tool
    def create_refund_request(order_number: str, reason: str) -> str:
        """Create a refund request for an existing order. This does not execute a refund."""
        reason = reason.strip()

        if not reason or len(reason) > 500:
            return json.dumps({
                "created": False,
                "message": "Reason must contain 1 to 500 characters."
            })

        with tenant_session(tenant_id) as session:
            query = select(Order).where(
                Order.order_number == order_number
            )

            if role == "customer":
                query = query.where(Order.customer_id == user_id)

            order = session.scalar(query)

            if not order:
                return json.dumps({
                    "created": False,
                    "message": "Order not found."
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

    return [lookup_order, create_refund_request]


