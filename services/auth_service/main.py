"""Auth & Team Microservice (port 8001)."""

from backend.app.api.v1 import auth, team
from services.common.app_factory import create_service_app

app = create_service_app(
    service_name="auth-team-service",
    description="Authentication, JWT issuance, and Team/Employee management.",
    routers=[auth.router, team.router],
)
