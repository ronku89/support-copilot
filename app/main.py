from fastapi import FastAPI

from app.api import auth, chat, documents

app = FastAPI(title="support-copilot")
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/health")
def health():
    return {"status": "ok"}

