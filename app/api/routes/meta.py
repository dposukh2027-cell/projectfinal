from fastapi import APIRouter
from sqlalchemy import text

from app.ai.orchestrator import get_gateway
from app.core.config import get_settings
from app.repositories.database import SessionLocal

router = APIRouter(tags=["system"])


@router.get("/health")
def health():
    settings = get_settings()
    storage = "ready"
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        storage = "unavailable"
    gateway = get_gateway()
    return {"status": "ok" if storage == "ready" else "degraded", "ready": storage == "ready", "version": settings.app_version, "commit": settings.app_commit, "provider": settings.ai_provider, "model": settings.ai_model, "mode": settings.ai_recorded_mode if settings.ai_provider == "recorded" else ("enabled" if settings.ai_enabled else "disabled"), "storage": storage, "circuit_breaker": gateway.breaker.state}


@router.get("/version")
def version():
    settings = get_settings()
    return {"version": settings.app_version, "commit": settings.app_commit}
