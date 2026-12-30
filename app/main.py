import logging

from fastapi import FastAPI

from app.api import auth, cases, chat, conversations, documents, health, orders, refunds, shipments
from app.middleware import RequestContextMiddleware
from app.request_context import RequestIdFilter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s",
)
for handler in logging.getLogger().handlers:
    handler.addFilter(RequestIdFilter())

app = FastAPI(title="support-copilot")
app.add_middleware(RequestContextMiddleware)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(refunds.router)

app.include_router(orders.router)
app.include_router(cases.router)
app.include_router(shipments.router)

