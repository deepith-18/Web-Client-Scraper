"""Async API Gateway (port 8000) routing /api/v1/* to domain microservices."""

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Dict

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.app.core.config import settings

SERVICES: Dict[str, str] = {
    "auth-team": os.getenv("AUTH_SERVICE_URL", "http://127.0.0.1:8001"),
    "scraper": os.getenv("SCRAPER_SERVICE_URL", "http://127.0.0.1:8002"),
    "crm": os.getenv("CRM_SERVICE_URL", "http://127.0.0.1:8003"),
    "analytics-finance": os.getenv("ANALYTICS_SERVICE_URL", "http://127.0.0.1:8004"),
}

# Maps first path segment after /api/v1/ to the owning microservice
ROUTE_TABLE: Dict[str, str] = {
    "auth": SERVICES["auth-team"],
    "team": SERVICES["auth-team"],
    "discovery": SERVICES["scraper"],
    "verification": SERVICES["scraper"],
    "audits": SERVICES["scraper"],
    "scoring": SERVICES["scraper"],
    "businesses": SERVICES["crm"],
    "crm": SERVICES["crm"],
    "analytics": SERVICES["analytics-finance"],
    "finance": SERVICES["analytics-finance"],
}

HOP_BY_HOP_HEADERS = {
    "host",
    "content-length",
    "transfer-encoding",
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "upgrade",
}


def resolve_upstream(path: str) -> str:
    """Resolve the upstream service base URL for a given /api/v1/<path>."""
    segment = path.lstrip("/").split("/", 1)[0]
    upstream = ROUTE_TABLE.get(segment)
    if not upstream:
        raise HTTPException(status_code=404, detail=f"No microservice registered for '/api/v1/{segment}'")
    return upstream


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(
        limits=httpx.Limits(max_connections=200, max_keepalive_connections=50),
        timeout=httpx.Timeout(60.0, connect=5.0),
    )
    try:
        yield
    finally:
        await app.state.http.aclose()


app = FastAPI(
    title=f"{settings.PROJECT_NAME} API Gateway",
    description="Async reverse-proxy gateway routing requests to domain microservices.",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

limiter = Limiter(key_func=get_remote_address, default_limits=["300/minute"])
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


@app.get("/", tags=["Gateway"])
def root():
    return {
        "name": settings.PROJECT_NAME,
        "architecture": "microservices",
        "status": "online",
        "version": "2.0.0",
        "services": list(SERVICES.keys()),
    }


@app.get("/health", tags=["Health"])
async def health_check(request: Request):
    client: httpx.AsyncClient = request.app.state.http

    async def probe(name: str, base_url: str):
        try:
            r = await client.get(f"{base_url}/health", timeout=2.0)
            return name, {"status": "healthy" if r.status_code == 200 else "unhealthy", "code": r.status_code}
        except Exception as exc:
            return name, {"status": "unreachable", "error": str(exc)}

    results = await asyncio.gather(*(probe(name, url) for name, url in SERVICES.items()))
    service_status = dict(results)
    all_healthy = all(v["status"] == "healthy" for v in service_status.values())
    return JSONResponse(
        status_code=200 if all_healthy else 503,
        content={"status": "healthy" if all_healthy else "degraded", "services": service_status},
    )


@app.api_route(
    f"{settings.API_V1_STR}/{{path:path}}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    include_in_schema=False,
)
async def proxy_api(path: str, request: Request):
    upstream_base = resolve_upstream(path)
    target_url = f"{upstream_base}{settings.API_V1_STR}/{path}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP_HEADERS}
    body = await request.body()

    try:
        upstream_res = await request.app.state.http.request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=body,
        )
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail=f"Upstream service unavailable ({upstream_base})")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail=f"Upstream service timed out ({upstream_base})")

    response_headers = {
        k: v for k, v in upstream_res.headers.items() if k.lower() not in HOP_BY_HOP_HEADERS
    }
    return Response(
        content=upstream_res.content,
        status_code=upstream_res.status_code,
        headers=response_headers,
    )
