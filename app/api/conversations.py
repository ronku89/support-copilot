from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from app.api.deps import require_role
from app.db.models import Conversation, Message, User
from app.db.session import tenant_session

router = APIRouter(prefix="/conversations", tags=["conversations"])
authenticated = require_role("customer")

STATE_ROLE = "state"
TITLE_MAX = 80


def _titles_for(session, tenant_id, conversation_ids) -> dict:
    if not conversation_ids:
        return {}
    rows = session.execute(
        select(Message.conversation_id, Message.content)
        .where(
            Message.tenant_id == tenant_id,
            Message.conversation_id.in_(conversation_ids),
            Message.role == "user",
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()
    titles = {}
    for conversation_id, content in rows:
        if conversation_id not in titles:
            titles[conversation_id] = content.strip()[:TITLE_MAX]
    return titles


@router.get("")
def list_conversations(limit: int = 20, offset: int = 0,
                       user: User = Depends(authenticated)):
    limit = max(1, min(limit, 50))
    offset = max(0, offset)
    with tenant_session(user.tenant_id) as s:
        last_activity = (
            select(
                Message.conversation_id.label("conversation_id"),
                func.max(Message.created_at).label("last_message_at"),
            )
            .where(Message.tenant_id == user.tenant_id, Message.role != STATE_ROLE)
            .group_by(Message.conversation_id)
            .subquery()
        )
        rows = s.execute(
            select(
                Conversation.id,
                Conversation.created_at,
                func.coalesce(last_activity.c.last_message_at,
                              Conversation.created_at).label("last_message_at"),
            )
            .join(last_activity,
                  last_activity.c.conversation_id == Conversation.id, isouter=True)
            .where(
                Conversation.tenant_id == user.tenant_id,
                Conversation.customer_id == user.customer_id,
            )
            .order_by(func.coalesce(last_activity.c.last_message_at,
                                    Conversation.created_at).desc())
            .limit(limit)
            .offset(offset)
        ).all()
        titles = _titles_for(s, user.tenant_id, [row.id for row in rows])
        return [
            {
                "id": str(row.id),
                "title": titles.get(row.id, ""),
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "last_message_at": row.last_message_at.isoformat() if row.last_message_at else None,
            }
            for row in rows
        ]


@router.get("/{conversation_id}/messages")
def list_messages(conversation_id: UUID, user: User = Depends(authenticated)):
    with tenant_session(user.tenant_id) as s:
        conv = s.get(Conversation, conversation_id)
        if conv is None or conv.tenant_id != user.tenant_id or conv.customer_id != user.customer_id:
            raise HTTPException(404, "Conversation not found")
        rows = s.scalars(
            select(Message)
            .where(
                Message.tenant_id == user.tenant_id,
                Message.conversation_id == conversation_id,
                Message.role != STATE_ROLE,
            )
            .order_by(Message.created_at.asc(), Message.id.asc())
        ).all()
        return [
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "citations": m.citations or [],
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in rows
        ]
