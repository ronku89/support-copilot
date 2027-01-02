import json
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from google.genai import errors
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select

from app.observability import observe
from app.agent.checkpoint import checkpointer, register_checkpoint_thread
from app.agent.graph import build_graph, classify
from app.api.limits import chat_limit, customer_chat_limit
from app.db.models import Conversation, Message, User
from app.db.session import tenant_session
from app.rag.cache import cached_answer

from app.guardrails import clean_input
from app.core import clock

SafeText = Annotated[str, Field(min_length=3, max_length=500), AfterValidator(clean_input)]

router = APIRouter(tags=["chat"])

STATE_ROLE = "state"
STATE_TTL_SECONDS = 30 * 60
CANCEL_WORDS = ("cancel", "never mind", "nevermind", "forget it", "stop")


def _is_cancel(message: str) -> bool:
    text = (message or "").strip().lower().rstrip("!.")
    return text in CANCEL_WORDS


def _load_state(session, tenant_id, conversation_id) -> dict:
    row = session.scalar(
        select(Message).where(
            Message.tenant_id == tenant_id,
            Message.conversation_id == conversation_id,
            Message.role == STATE_ROLE,
        ).order_by(Message.created_at.desc(), Message.id.desc()).limit(1)
    )
    if row is None:
        return {}
    try:
        data = json.loads(row.content)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(session, tenant_id, conversation_id, state: dict | None) -> None:
    rows = session.scalars(
        select(Message).where(
            Message.tenant_id == tenant_id,
            Message.conversation_id == conversation_id,
            Message.role == STATE_ROLE,
        )
    ).all()
    if not state or not state.get("pending_intent"):
        for row in rows:
            session.delete(row)
        return
    if rows:
        rows[0].content = json.dumps(state)
        for extra in rows[1:]:
            session.delete(extra)
        return
    session.add(Message(
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        role=STATE_ROLE,
        content=json.dumps(state),
    ))


class AskIn(BaseModel):
    question: SafeText


class ChatIn(BaseModel):
    message: SafeText
    conversation_id: UUID | None = None


def _visibility_scope(user: User) -> str:
    return "public" if user.role == "customer" else "public+internal"


@router.post("/ask")
def ask(body: AskIn, user: User = Depends(chat_limit)):
    try:
        return cached_answer(user.tenant_id, body.question, _visibility_scope(user))
    except errors.APIError as e:
        raise HTTPException(502, f"AI service error ({e.code})")


@router.post("/chat")
@observe(name="chat", capture_input=False, capture_output=False)
def chat(body: ChatIn, user: User = Depends(customer_chat_limit)):
    with tenant_session(user.tenant_id) as s:
        if body.conversation_id:
            conversation = s.get(Conversation, body.conversation_id)
            if (conversation is None or conversation.tenant_id != user.tenant_id
                    or conversation.customer_id != user.customer_id):
                raise HTTPException(404, "Conversation not found")
        else:
            conversation = Conversation(
                tenant_id=user.tenant_id,
                customer_id=user.customer_id,
                created_by_user_id=user.id,
            )
            s.add(conversation)
            s.flush()
        conversation_id = conversation.id

        previous_messages = s.scalars(
            select(Message)
            .where(
                Message.tenant_id == user.tenant_id,
                Message.conversation_id == conversation_id,
                Message.role != STATE_ROLE,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(10)
        ).all()

        prior_state = _load_state(s, user.tenant_id, conversation_id)
        if prior_state:
            updated_at = prior_state.get("updated_at")
            if isinstance(updated_at, int):
                age = clock.now().timestamp() - updated_at
                if age > STATE_TTL_SECONDS:
                    _save_state(s, user.tenant_id, conversation_id, None)
                    prior_state = {}

        history = [
            {"role": message.role, "content": message.content}
            for message in reversed(previous_messages)
        ]

        s.add(
            Message(
                tenant_id=user.tenant_id,
                conversation_id=conversation_id,
                role="user",
                content=body.message,
            )
        )

    if _is_cancel(body.message) and prior_state.get("pending_intent"):
        with tenant_session(user.tenant_id) as s:
            _save_state(s, user.tenant_id, conversation_id, None)
            s.add(Message(
                tenant_id=user.tenant_id,
                conversation_id=conversation_id,
                role="assistant",
                content="Cancelled the pending request.",
            ))
        return {
            "conversation_id": conversation_id,
            "answer": "Cancelled the pending request.",
            "citations": [],
            "status": "done",
            "refund_id": None,
            "case_id": None,
        }

    thread_id = str(uuid4())
    register_checkpoint_thread(user.tenant_id, thread_id)
    config = {"configurable": {"thread_id": thread_id}}
    state = {
        "question": body.message,
        "history": history,
        "user_id": str(user.id),
        "customer_id": str(user.customer_id) if user.customer_id else None,
        "tenant_id": str(user.tenant_id),
        "role": user.role,
        "prior": prior_state,
    }
    try:
        with checkpointer(user.tenant_id) as saver:
            result = build_graph(saver, router=classify).invoke(state, config)
    except errors.APIError as e:
        raise HTTPException(502, f"AI service error ({e.code})")

    citations = result.get("citations", [])
    pending_state = result.get("pending_state")
    with tenant_session(user.tenant_id) as s:
        s.add(
            Message(
                tenant_id=user.tenant_id,
                conversation_id=conversation_id,
                role="assistant",
                content=result["answer"],
                citations=citations,
            )
        )
        if pending_state is not None:
            merged = dict(prior_state)
            if pending_state.get("pending_intent"):
                merged.update(pending_state)
                merged["updated_at"] = int(clock.now().timestamp())
                _save_state(s, user.tenant_id, conversation_id, merged)
            else:
                _save_state(s, user.tenant_id, conversation_id, None)
    return {
        "conversation_id": conversation_id,
        "answer": result["answer"],
        "citations": citations,
        "status": "pending_approval" if "__interrupt__" in result else "done",
        "refund_id": result.get("refund_id") or None,
        "case_id": result.get("case_id") or None,
    }
