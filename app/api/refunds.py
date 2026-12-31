from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy import select

from app.agent.checkpoint import checkpointer
from app.agent.decisions import apply_decision
from app.agent.graph import build_graph
from app.api.deps import require_role
from app.db.models import RefundRequest, Tenant, User
from app.db.session import tenant_session
from app.guardrails import redact

router = APIRouter(prefix="/refunds", tags=["refunds"])
agent_only = require_role("support_agent", "support_lead")


class DecisionIn(BaseModel):
    approved: bool


@router.get("")
def pending(user: User = Depends(agent_only)):
    with tenant_session(user.tenant_id) as s:
        rows = s.scalars(
            select(RefundRequest)
            .where(RefundRequest.status == "pending")
            .order_by(RefundRequest.created_at)
        ).all()
        return [{"id": r.id, "amount": r.amount, "reason": redact(r.reason)} for r in rows]


@router.post("/{refund_id}/decision")
def decide(refund_id: UUID, body: DecisionIn, user: User = Depends(agent_only)):
    with tenant_session(user.tenant_id) as s:
        request = s.get(RefundRequest, refund_id)

        if request is None:
            raise HTTPException(404, "Refund request not found")

        if request.status != "pending":
            raise HTTPException(409, "Already reviewed")

        if request.requested_by == user.id:
            raise HTTPException(403, "You cannot review your own request")

        if user.role == "support_agent":
            tenant = s.get(Tenant, user.tenant_id)
            if tenant is not None and request.amount > tenant.refund_agent_limit:
                raise HTTPException(
                    403,
                    f"Refund amount exceeds agent limit ({tenant.refund_agent_limit}). "
                    "Escalate to a support lead.",
                )

        thread_id = request.thread_id
        requester_id = request.requested_by

    if not thread_id:
        try:
            message = apply_decision(user.tenant_id, refund_id, user.id, body.approved)
        except PermissionError as exc:
            raise HTTPException(403, str(exc))
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        return {"id": refund_id, "message": message}

    with checkpointer(user.tenant_id) as saver:
        graph = build_graph(saver)
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = graph.get_state(config)

        if not snapshot or not snapshot.values:
            raise HTTPException(409, "Refund workflow state not found")

        state = snapshot.values

        if (
            state.get("tenant_id") != str(user.tenant_id)
            or state.get("refund_id") != str(refund_id)
            or state.get("user_id") != str(requester_id)
        ):
            raise HTTPException(403, "Refund workflow authorization failed")

        if snapshot.next != ("approval",):
            raise HTTPException(409, "Refund workflow is not awaiting approval")

        result = graph.invoke(
            Command(
                resume={
                    "approved": body.approved,
                    "reviewer_id": str(user.id),
                }
            ),
            config,
        )

    return {"id": refund_id, "message": result["answer"]}
