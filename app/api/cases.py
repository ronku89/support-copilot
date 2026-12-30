from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field

from app.api.deps import require_role
from app.db.models import User
from app.db.session import tenant_session
from app.guardrails import redact
from app.services import cases

router = APIRouter(tags=["support cases"])
customer_only = require_role("customer")
staff_only = require_role("support_agent", "admin")

Status = Literal["open", "in_progress", "resolved", "closed"]
Priority = Literal["low", "normal", "high", "urgent"]


class CaseIn(BaseModel):
    subject: Annotated[str, Field(min_length=3, max_length=200), AfterValidator(redact)]
    description: Annotated[str, Field(min_length=3, max_length=2000), AfterValidator(redact)]
    order_id: UUID | None = None


class CaseUpdate(BaseModel):
    status: Status | None = None
    priority: Priority | None = None
    assigned_to: UUID | None = None


@router.post("/cases", status_code=201)
def create_case(body: CaseIn, user: User = Depends(customer_only)):
    try:
        with tenant_session(user.tenant_id) as s:
            return cases.create_case(s, user.tenant_id, user.id, body.subject,
                                     body.description, body.order_id)
    except cases.CaseValidationError as e:
        raise HTTPException(400, str(e))


@router.get("/cases")
def my_cases(limit: int = 20, offset: int = 0, user: User = Depends(customer_only)):
    with tenant_session(user.tenant_id) as s:
        return cases.list_cases_for_user(
            s, user.tenant_id, user.id, max(1, min(limit, 50)), max(0, offset))


@router.get("/cases/{case_id}")
def my_case(case_id: UUID, user: User = Depends(customer_only)):
    try:
        with tenant_session(user.tenant_id) as s:
            return cases.get_case(s, user.tenant_id, case_id, user.id)
    except cases.CaseNotFoundError:
        raise HTTPException(404, "Case not found")


@router.get("/support/cases")
def all_cases(status: Status | None = None, limit: int = 20, offset: int = 0,
              user: User = Depends(staff_only)):
    with tenant_session(user.tenant_id) as s:
        return cases.list_cases_for_tenant(
            s, user.tenant_id, max(1, min(limit, 50)), max(0, offset), status)


@router.patch("/support/cases/{case_id}")
def update_case(case_id: UUID, body: CaseUpdate, user: User = Depends(staff_only)):
    try:
        with tenant_session(user.tenant_id) as s:
            return cases.update_case(
                s, user.tenant_id, case_id, user.id, body.status, body.priority,
                body.assigned_to, update_assignment="assigned_to" in body.model_fields_set)
    except cases.CaseNotFoundError:
        raise HTTPException(404, "Case not found")
    except cases.CaseValidationError as e:
        raise HTTPException(400, str(e))
