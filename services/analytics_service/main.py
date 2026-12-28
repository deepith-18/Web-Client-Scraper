"""Analytics & Finance Microservice (port 8004)."""

from backend.app.api.v1 import analytics, finance
from services.common.app_factory import create_service_app

app = create_service_app(
    service_name="analytics-finance-service",
    description="Dashboard analytics, funnel metrics, and company finance tracking.",
    routers=[analytics.router, finance.router],
)
