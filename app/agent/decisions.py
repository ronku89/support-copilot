from datetime import datetime, timezone
from uuid import UUID

from app.db.models import AuditLog, RefundRequest, User
from app.db.session import tenant_session


def apply_decision(tenant_id: UUID, refund_id: UUID, reviewer_id: UUID, approved: bool) -> str:
    with tenant_session(tenant_id) as s:
        reviewer = s.get(User, reviewer_id)
        if reviewer is None or reviewer.role != "support_agent":
            raise PermissionError("Only a support agent can review refunds")

        request = s.get(RefundRequest, refund_id, with_for_update=True)
        if request is None:
            raise LookupError("Refund request not found")

        if request.requested_by == reviewer.id:
            raise PermissionError("A reviewer cannot approve their own refund request")

        if request.status != "pending":
            return "This refund was already reviewed."

        request.status = "approved" if approved is True else "rejected"
        request.reviewed_by = reviewer.id
        request.reviewed_at = datetime.now(timezone.utc)

        s.add(
            AuditLog(
                tenant_id=tenant_id,
                user_id=reviewer.id,
                action=f"refund.{request.status}",
                details={"refund_request_id": str(refund_id)},
            )
        )
        return f"Refund request {request.status}."
