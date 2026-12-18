"""FastAPI application entrypoint, middleware registration, lifespan seeding, and versioned API router."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.routes.auth import router as auth_router
from app.api.routes.executions import router as executions_router
from app.api.routes.operations import (
    agents_router,
    analytics_router,
    bugs_router,
    notifications_router,
    reports_router,
    schedules_router,
)
from app.api.routes.projects import router as projects_router
from app.api.routes.test_cases import router as test_cases_router
from app.core.config import get_settings
from app.core.logging import logger
from app.core.rate_limit import SecurityAndRateLimitMiddleware
from app.core.scheduler import schedule_runner
from app.db.seed import seed_database
from app.db.session import Base, SessionLocal, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ensure tables exist in dev/test and seed initial RBAC + AI agents."""
    settings = get_settings()
    settings.artifacts_path  # ensure artifact directories exist
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    schedule_runner.start()
    logger.info(
        "Autonomous QA Testing Agent started | env=%s | ai_mode=%s",
        settings.APP_ENV,
        settings.effective_ai_mode,
    )
    try:
        yield
    finally:
        await schedule_runner.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="AI-Powered Autonomous Software QA Testing and Automation Platform",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityAndRateLimitMiddleware)

    @app.get("/health", tags=["System"])
    @app.get(f"{settings.API_V1_PREFIX}/health", tags=["System"])
    def health_check():
        db = SessionLocal()
        db_ok = False
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
        finally:
            db.close()
        return {
            "status": "healthy" if db_ok else "degraded",
            "database": "connected" if db_ok else "error",
            "ai_mode": settings.effective_ai_mode,
            "version": "1.0.0",
        }

    prefix = settings.API_V1_PREFIX
    app.include_router(auth_router, prefix=prefix)
    app.include_router(projects_router, prefix=prefix)
    app.include_router(test_cases_router, prefix=prefix)
    app.include_router(executions_router, prefix=prefix)
    app.include_router(bugs_router, prefix=prefix)
    app.include_router(agents_router, prefix=prefix)
    app.include_router(reports_router, prefix=prefix)
    app.include_router(analytics_router, prefix=prefix)
    app.include_router(schedules_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    return app


app = create_app()
