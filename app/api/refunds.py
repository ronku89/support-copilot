from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy import select

from app.agent.checkpoint import checkpointer
from app.agent.decisions import apply_decision
from app.agent.graph import build_graph
from app.api.deps import require_role
from app.db.models import RefundRequest, User
from app.db.session import tenant_session

router = APIRouter(prefix="/refunds", tags=["refunds"])
agent_only = require_role("support_agent")


class DecisionIn(BaseModel):
    approved: bool


@router.get("")
def pending(user: User = Depends(agent_only)):
    with tenant_session(user.tenant_id) as s:
        rows = s.scalars(select(RefundRequest)
                         .where(RefundRequest.status == "pending")
                         .order_by(RefundRequest.created_at)).all()
        return [{"id": r.id, "amount": r.amount, "reason": r.reason} for r in rows]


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
        thread_id = request.thread_id
    with checkpointer() as saver:
        graph = build_graph(saver)
        config = {"configurable": {"thread_id": thread_id or ""}}
        if thread_id and graph.get_state(config).next == ("approval",):
            message = graph.invoke(Command(resume={
                "approved": body.approved, "reviewer_id": str(user.id)}), config)["answer"]
        else:
            # the workflow never reached the pause (crash), the database row still counts
            message = apply_decision(user.tenant_id, refund_id, user.id, body.approved)
    return {"id": refund_id, "message": message}
