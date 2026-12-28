"""Shared FastAPI application factory for Demanex microservices."""

from typing import Iterable
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.app.core.config import settings
from backend.app.core.database import Base, engine, run_migrations
import backend.app.models  # noqa: F401 - register all SQLAlchemy models


def create_service_app(
    service_name: str,
    description: str,
    routers: Iterable[APIRouter],
    init_db: bool = True,
) -> FastAPI:
    """Create a configured FastAPI microservice with shared middleware and health endpoint."""
    if init_db:
        Base.metadata.create_all(bind=engine)
        run_migrations()

    app = FastAPI(
        title=f"{settings.PROJECT_NAME} — {service_name}",
        description=description,
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if "server" in response.headers:
            del response.headers["server"]
        return response

    for router in routers:
        app.include_router(router, prefix=settings.API_V1_STR)

    @app.get("/health", tags=["Health"])
    def health_check():
        return {"status": "healthy", "service": service_name}

    return app
