import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.redis import client
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    # liveness: the process is running
    return {"status": "ok"}


@router.get("/ready")
def ready():
    checks = {"database": "ok", "redis": "ok"}
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Database check failed")
        checks["database"] = "down"
    try:
        client.ping()
    except RedisError:
        logger.exception("Redis check failed")
        checks["redis"] = "down"

    if checks["database"] == "down":
        return JSONResponse({"status": "unavailable", **checks}, status_code=503)
    status = "degraded" if checks["redis"] == "down" else "ready"
    return {"status": status, **checks}
