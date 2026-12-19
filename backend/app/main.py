"""FastAPI application factory and lifespan configuration."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.core.access import authorize
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.core.security import InMemoryRateLimitMiddleware
from app.db.seed import seed_reference_data
from app.db.session import get_session_factory, init_db
from app.services.jobs import Inbox

logger = get_logger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)
    if settings.invoice_users is None and settings.app_env not in {"development", "testing", "docker"}:
        raise ValueError("INVOICE_USERS must be configured outside demo mode")
    if settings.invoice_users is not None and (
        not settings.invoice_users
        or any(
            not name
            or len(name) > 100
            or ":" in name
            or not name.isascii()
            or not account.password.get_secret_value().isascii()
            for name, account in settings.invoice_users.items()
        )
    ):
        raise ValueError("Configure at least one valid HTTP Basic account with ASCII credentials")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        settings.storage_path.mkdir(parents=True, exist_ok=True)
        init_db()
        factory = get_session_factory()
        with factory() as db:
            seeded = seed_reference_data(db, repo_root=settings.repo_root)
            logger.info("Application startup complete", extra={"structured": seeded})
        inbox = Inbox(factory, settings)
        _app.state.inbox = inbox
        async with inbox.consume():
            yield

    app = FastAPI(
        title="Invoice Intelligence AI API",
        version="1.0.0",
        description=(
            "Educational intelligent document processing API for invoice extraction, "
            "deterministic purchase-order reconciliation, and human-in-the-loop review."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    app.add_middleware(InMemoryRateLimitMiddleware, requests_per_minute=settings.rate_limit_per_minute)
    app.state.settings = settings
    app.dependency_overrides[get_settings] = lambda: settings
    app.include_router(api_router, dependencies=[Depends(authorize)])

    @app.get("/api/v1/ready")
    def ready() -> dict[str, bool]:
        return {"ready": True}

    return app


app = create_app()
