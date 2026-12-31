from uuid import UUID

from app.core import clock
from app.db.models import AuditLog, RefundRequest, Tenant, User
from app.db.session import tenant_session


def apply_decision(tenant_id: UUID, refund_id: UUID, reviewer_id: UUID, approved: bool) -> str:
    with tenant_session(tenant_id) as s:
        reviewer = s.get(User, reviewer_id)
        if reviewer is None or reviewer.role not in ("support_agent", "support_lead"):
            raise PermissionError("Only a support agent or lead can review refunds")

        request = s.get(RefundRequest, refund_id, with_for_update=True)
        if request is None:
            raise LookupError("Refund request not found")

        if request.requested_by == reviewer.id:
            raise PermissionError("A reviewer cannot approve their own refund request")

        if request.status != "pending":
            return "This refund was already reviewed."

        if reviewer.role == "support_agent":
            tenant = s.get(Tenant, tenant_id)
            if tenant is None:
                raise LookupError("Tenant not found")
            if request.amount > tenant.refund_agent_limit:
                raise PermissionError(
                    f"Refund amount {request.amount} exceeds the agent approval limit "
                    f"{tenant.refund_agent_limit}. Escalate to a support lead."
                )

        request.status = "approved" if approved is True else "rejected"
        request.reviewed_by = reviewer.id
        request.reviewed_at = clock.now()

        s.add(
            AuditLog(
                tenant_id=tenant_id,
                user_id=reviewer.id,
                action=f"refund.{request.status}",
                details={"refund_request_id": str(refund_id)},
            )
        )
        return f"Refund request {request.status}."
