from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import auth, meta, tickets
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.repositories.database import init_db
from app.schemas.errors import register_error_handlers


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_file, settings.log_max_bytes, settings.log_backup_count)
    init_db()
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.add_middleware(RequestContextMiddleware)
register_error_handlers(app)
app.include_router(meta.router)
app.include_router(auth.router, prefix="/api")
app.include_router(tickets.router, prefix="/api")
app.mount("/", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True), name="static")
