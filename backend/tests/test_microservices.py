"""Tests for the microservices split and API Gateway routing."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from services.analytics_service.main import app as analytics_app
from services.auth_service.main import app as auth_app
from services.crm_service.main import app as crm_app
from services.gateway.main import SERVICES, app as gateway_app, resolve_upstream
from services.scraper_service.main import app as scraper_app


@pytest.mark.parametrize(
    "service_app,expected_name,expected_prefix",
    [
        (auth_app, "auth-team-service", "/api/v1/auth"),
        (scraper_app, "scraper-service", "/api/v1/discovery"),
        (crm_app, "crm-service", "/api/v1/businesses"),
        (analytics_app, "analytics-finance-service", "/api/v1/analytics"),
    ],
)
def test_microservice_health_and_routes(service_app, expected_name, expected_prefix):
    client = TestClient(service_app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "healthy", "service": expected_name}

    route_paths = list(service_app.openapi()["paths"].keys())
    assert any(p.startswith(expected_prefix) for p in route_paths)


def test_gateway_route_resolution():
    assert resolve_upstream("auth/login-json") == SERVICES["auth-team"]
    assert resolve_upstream("team/members") == SERVICES["auth-team"]
    assert resolve_upstream("discovery/sources") == SERVICES["scraper"]
    assert resolve_upstream("verification/queue") == SERVICES["scraper"]
    assert resolve_upstream("audits/run") == SERVICES["scraper"]
    assert resolve_upstream("scoring/recalculate") == SERVICES["scraper"]
    assert resolve_upstream("businesses/123") == SERVICES["crm"]
    assert resolve_upstream("crm/outreach") == SERVICES["crm"]
    assert resolve_upstream("analytics/overview") == SERVICES["analytics-finance"]
    assert resolve_upstream("finance/expenses") == SERVICES["analytics-finance"]

    with pytest.raises(HTTPException) as exc:
        resolve_upstream("unknown/path")
    assert exc.value.status_code == 404


def test_gateway_root():
    with TestClient(gateway_app) as client:
        res = client.get("/")
        assert res.status_code == 200
        body = res.json()
        assert body["architecture"] == "microservices"
        assert set(body["services"]) == {"auth-team", "scraper", "crm", "analytics-finance"}
