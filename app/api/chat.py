from fastapi import APIRouter, Depends, HTTPException
from google.genai import errors
from pydantic import BaseModel, Field

from app.api.deps import current_user
from app.db.models import User
from app.rag.answer import answer_question

router = APIRouter(tags=["chat"])


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.post("/ask")
def ask(body: AskIn, user: User = Depends(current_user)):
    try:
        return answer_question(user.tenant_id, body.question)
    except errors.APIError as e:
        raise HTTPException(502, f"AI service error ({e.code})")
