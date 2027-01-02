from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Customer, Order, SupportCase, User
from app.core import clock


class CaseNotFoundError(Exception):
    """Raised when a support case does not exist or is not accessible."""


class CasePermissionError(Exception):
    """Raised when an actor is not allowed to perform a case action."""


class CaseValidationError(Exception):
    """Raised when support case data or an update is invalid."""


def _case_out(case: SupportCase) -> dict:
    return {
        "id": str(case.id),
        "case_number": case.case_number,
        "customer_id": str(case.customer_id),
        "order_id": str(case.order_id) if case.order_id else None,
        "subject": case.subject,
        "description": case.description,
        "status": case.status,
        "priority": case.priority,
        "assigned_to": str(case.assigned_to) if case.assigned_to else None,
        "created_at": case.created_at.isoformat() if case.created_at else None,
        "updated_at": case.updated_at.isoformat() if case.updated_at else None,
        "resolved_at": case.resolved_at.isoformat() if case.resolved_at else None,
    }


def create_case(
    session: Session,
    tenant_id: UUID,
    customer_id: UUID,
    actor_user_id: UUID,
    subject: str,
    description: str,
    order_id: UUID | None = None,
) -> dict:
    customer = session.scalars(
        select(Customer).where(
            Customer.tenant_id == tenant_id,
            Customer.id == customer_id,
        )
    ).first()
    if customer is None:
        raise CaseValidationError("A valid customer identity is required.")

    actor = session.scalars(
        select(User).where(
            User.tenant_id == tenant_id,
            User.id == actor_user_id,
            User.role == "customer",
            User.customer_id == customer_id,
        )
    ).first()
    if actor is None:
        raise CaseValidationError("A valid linked customer account is required.")

    if order_id is not None:
        order = session.scalars(
            select(Order).where(
                Order.tenant_id == tenant_id,
                Order.id == order_id,
                Order.customer_id == customer_id,
            )
        ).first()
        if order is None:
            raise CaseValidationError("The selected order was not found.")

    subject = subject.strip()
    description = description.strip()
    if not subject or not description:
        raise CaseValidationError("Subject and description are required.")

    case = SupportCase(
        tenant_id=tenant_id,
        case_number=f"CASE-{uuid4().hex[:10].upper()}",
        customer_id=customer_id,
        order_id=order_id,
        subject=subject,
        description=description,
        status="open",
        priority="normal",
    )
    session.add(case)
    session.flush()

    session.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=actor_user_id,
            action="case.created",
            details={
                "case_id": str(case.id),
                "case_number": case.case_number,
                "order_id": str(order_id) if order_id else None,
            },
        )
    )
    return _case_out(case)


def list_cases_for_user(
    session: Session,
    tenant_id: UUID,
    customer_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> list[dict]:
    rows = session.scalars(
        select(SupportCase)
        .where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.customer_id == customer_id,
        )
        .order_by(SupportCase.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_case_out(case) for case in rows]


def list_cases_for_tenant(
    session: Session,
    tenant_id: UUID,
    limit: int = 20,
    offset: int = 0,
    status: str | None = None,
) -> list[dict]:
    query = select(SupportCase).where(SupportCase.tenant_id == tenant_id)
    if status is not None:
        if status not in {"open", "in_progress", "resolved", "closed"}:
            raise CaseValidationError("Invalid case status.")
        query = query.where(SupportCase.status == status)

    rows = session.scalars(
        query.order_by(SupportCase.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return [_case_out(case) for case in rows]


def get_case(
    session: Session,
    tenant_id: UUID,
    case_id: UUID,
    customer_id: UUID | None = None,
) -> dict:
    query = select(SupportCase).where(
        SupportCase.tenant_id == tenant_id,
        SupportCase.id == case_id,
    )
    if customer_id is not None:
        query = query.where(SupportCase.customer_id == customer_id)

    case = session.scalars(query).first()
    if case is None:
        raise CaseNotFoundError(f"Support case {case_id} not found.")
    return _case_out(case)


def update_case(
    session: Session,
    tenant_id: UUID,
    case_id: UUID,
    actor_id: UUID,
    status: str | None = None,
    priority: str | None = None,
    assigned_to: UUID | None = None,
    update_assignment: bool = False,
) -> dict:
    case = session.scalars(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.id == case_id,
        ).with_for_update()
    ).first()
    if case is None:
        raise CaseNotFoundError(f"Support case {case_id} not found.")

    actor = session.scalars(
        select(User).where(
            User.tenant_id == tenant_id,
            User.id == actor_id,
            User.role.in_(["support_agent", "support_lead", "admin"]),
        )
    ).first()
    if actor is None:
        raise CaseValidationError("Only support staff can update cases.")

    if update_assignment and actor.role not in {"support_lead", "admin"}:
        raise CasePermissionError(
            "Only support leads or admins can assign or unassign cases."
        )

    if status is not None and status not in {
        "open", "in_progress", "resolved", "closed"
    }:
        raise CaseValidationError("Invalid case status.")

    if priority is not None and priority not in {
        "low", "normal", "high", "urgent"
    }:
        raise CaseValidationError("Invalid case priority.")

    if update_assignment and assigned_to is not None:
        assignee = session.scalars(
            select(User).where(
                User.tenant_id == tenant_id,
                User.id == assigned_to,
                User.role.in_(["support_agent", "admin"]),
            )
        ).first()
        if assignee is None:
            raise CaseValidationError(
                "Assignee must be a support agent or admin in this tenant."
            )

    changes = {}

    if status is not None and case.status != status:
        case.status = status
        if status == "resolved":
            case.resolved_at = clock.now()
        elif status != "closed":
            case.resolved_at = None
        changes["status"] = status

    if priority is not None and case.priority != priority:
        case.priority = priority
        changes["priority"] = priority

    if update_assignment and case.assigned_to != assigned_to:
        case.assigned_to = assigned_to
        changes["assigned_to"] = str(assigned_to) if assigned_to else None

    if changes:
        case.updated_at = clock.now()
        session.add(
            AuditLog(
                tenant_id=tenant_id,
                user_id=actor_id,
                action="case.updated",
                details={"case_id": str(case.id), "changes": changes},
            )
        )

    session.flush()
    return _case_out(case)
