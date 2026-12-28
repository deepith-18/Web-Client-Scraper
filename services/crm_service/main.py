"""CRM & Businesses Microservice (port 8003)."""

from backend.app.api.v1 import businesses, crm
from services.common.app_factory import create_service_app

app = create_service_app(
    service_name="crm-service",
    description="Business directory, CRM pipeline, outreach sequences, and call logs.",
    routers=[businesses.router, crm.router],
)
