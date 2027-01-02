from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CaseMessage, SupportCase, User
from app.guardrails import redact


class CaseMessageNotFoundError(Exception):
    """Raised when a support case does not exist."""


class CaseMessageValidationError(Exception):
    """Raised when a case message is invalid."""


def _message_out(message: CaseMessage) -> dict:
    return {
        "id": str(message.id),
        "sender_id": str(message.sender_id),
        "sender_role": message.sender_role,
        "body": redact(message.body),
        "is_internal": message.is_internal,
        "created_at": (
            message.created_at.isoformat() if message.created_at else None
        ),
    }


def list_case_messages(
    session: Session,
    tenant_id: UUID,
    case_id: UUID,
) -> list[dict]:
    case = session.scalars(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.id == case_id,
        )
    ).first()

    if case is None:
        raise CaseMessageNotFoundError("Support case not found.")

    messages = session.scalars(
        select(CaseMessage)
        .where(
            CaseMessage.tenant_id == tenant_id,
            CaseMessage.case_id == case_id,
        )
        .order_by(CaseMessage.created_at, CaseMessage.id)
    ).all()

    return [_message_out(message) for message in messages]


def create_case_message(
    session: Session,
    tenant_id: UUID,
    case_id: UUID,
    sender_id: UUID,
    body: str,
    is_internal: bool = False,
) -> dict:
    case = session.scalars(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.id == case_id,
        )
    ).first()

    if case is None:
        raise CaseMessageNotFoundError("Support case not found.")

    sender = session.scalars(
        select(User).where(
            User.tenant_id == tenant_id,
            User.id == sender_id,
            User.role.in_(["support_agent", "support_lead", "admin"]),
        )
    ).first()

    if sender is None:
        raise CaseMessageValidationError(
            "Only support staff can send staff messages."
        )

    cleaned_body = redact(body).strip()

    if not cleaned_body:
        raise CaseMessageValidationError("Message body cannot be empty.")

    if len(cleaned_body) > 5000:
        raise CaseMessageValidationError(
            "Message body cannot exceed 5000 characters."
        )

    message = CaseMessage(
        tenant_id=tenant_id,
        case_id=case_id,
        sender_id=sender.id,
        sender_role=sender.role,
        body=cleaned_body,
        is_internal=is_internal,
    )

    session.add(message)
    session.flush()
    session.refresh(message)

    return _message_out(message)


def list_customer_case_messages(
    session: Session,
    tenant_id: UUID,
    case_id: UUID,
    customer_id: UUID,
) -> list[dict]:
    case = session.scalars(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.id == case_id,
            SupportCase.customer_id == customer_id,
        )
    ).first()

    if case is None:
        raise CaseMessageNotFoundError("Support case not found.")

    messages = session.scalars(
        select(CaseMessage)
        .where(
            CaseMessage.tenant_id == tenant_id,
            CaseMessage.case_id == case_id,
            CaseMessage.is_internal.is_(False),
        )
        .order_by(CaseMessage.created_at, CaseMessage.id)
    ).all()

    return [_message_out(message) for message in messages]


def create_customer_case_message(
    session: Session,
    tenant_id: UUID,
    case_id: UUID,
    customer_id: UUID,
    sender_id: UUID,
    body: str,
) -> dict:
    case = session.scalars(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.id == case_id,
            SupportCase.customer_id == customer_id,
        )
    ).first()

    if case is None:
        raise CaseMessageNotFoundError("Support case not found.")

    sender = session.scalars(
        select(User).where(
            User.tenant_id == tenant_id,
            User.id == sender_id,
            User.role == "customer",
            User.customer_id == customer_id,
        )
    ).first()

    if sender is None:
        raise CaseMessageValidationError(
            "A linked customer account is required to send a message."
        )

    cleaned_body = redact(body).strip()

    if not cleaned_body:
        raise CaseMessageValidationError("Message body cannot be empty.")

    if len(cleaned_body) > 5000:
        raise CaseMessageValidationError(
            "Message body cannot exceed 5000 characters."
        )

    message = CaseMessage(
        tenant_id=tenant_id,
        case_id=case_id,
        sender_id=sender.id,
        sender_role="customer",
        body=cleaned_body,
        is_internal=False,
    )

    session.add(message)
    session.flush()
    session.refresh(message)

    return _message_out(message)
