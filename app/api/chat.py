from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from google.genai import errors
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select

from app.observability import observe
from app.agent.checkpoint import checkpointer, register_checkpoint_thread
from app.agent.graph import build_graph, classify
from app.api.limits import chat_limit
from app.db.models import Conversation, Message, User
from app.db.session import tenant_session
from app.rag.cache import cached_answer

from app.guardrails import clean_input

SafeText = Annotated[str, Field(min_length=3, max_length=500), AfterValidator(clean_input)]

router = APIRouter(tags=["chat"])


class AskIn(BaseModel):
    question: SafeText


class ChatIn(BaseModel):
    message: SafeText
    conversation_id: UUID | None = None


@router.post("/ask")
def ask(body: AskIn, user: User = Depends(chat_limit)):
    try:
        return cached_answer(user.tenant_id, body.question)
    except errors.APIError as e:
        raise HTTPException(502, f"AI service error ({e.code})")


@router.post("/chat")
@observe(name="chat", capture_input=False, capture_output=False)
def chat(body: ChatIn, user: User = Depends(chat_limit)):
    with tenant_session(user.tenant_id) as s:
        if body.conversation_id:
            conversation = s.get(Conversation, body.conversation_id)
            if conversation is None or conversation.user_id != user.id:
                raise HTTPException(404, "Conversation not found")
        else:
            conversation = Conversation(tenant_id=user.tenant_id, user_id=user.id)
            s.add(conversation)
            s.flush()
        conversation_id = conversation.id

        previous_messages = s.scalars(
            select(Message)
            .where(
                Message.tenant_id == user.tenant_id,
                Message.conversation_id == conversation_id,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(10)
        ).all()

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

    thread_id = str(uuid4())
    register_checkpoint_thread(user.tenant_id, thread_id)
    config = {"configurable": {"thread_id": thread_id}}
    state = {
        "question": body.message,
        "history": history,
        "user_id": str(user.id),
        "tenant_id": str(user.tenant_id),
        "role": user.role,
    }
    try:
        with checkpointer(user.tenant_id) as saver:
            result = build_graph(saver, router=classify).invoke(state, config)
    except errors.APIError as e:
        raise HTTPException(502, f"AI service error ({e.code})")

    citations = result.get("citations", [])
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
    return {
        "conversation_id": conversation_id,
        "answer": result["answer"],
        "citations": citations,
        "status": "pending_approval" if "__interrupt__" in result else "done",
        "refund_id": result.get("refund_id") or None,
    }
