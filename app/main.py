from fastapi import FastAPI

from app.api import auth, chat, documents, health, refunds

app = FastAPI(title="support-copilot")
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(refunds.router)
