"""Scraper, Verification, Audits & Scoring Microservice (port 8002)."""

from backend.app.api.v1 import audits, discovery, scoring, verification
from services.common.app_factory import create_service_app

app = create_service_app(
    service_name="scraper-service",
    description="Lead discovery, contact verification, website audits, and scoring.",
    routers=[discovery.router, verification.router, audits.router, scoring.router],
)
