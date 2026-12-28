"""RBAC and authentication enforcement tests across microservices."""

import uuid
from fastapi.testclient import TestClient

from backend.app.core.database import SessionLocal
from backend.app.core.security import create_access_token, get_password_hash
from backend.app.models.user import User, default_permissions
from services.analytics_service.main import app as analytics_app
from services.auth_service.main import app as auth_app
from services.crm_service.main import app as crm_app
from services.scraper_service.main import app as scraper_app


def _make_user(db, role: str) -> tuple[User, str]:
    user = User(
        email=f"rbac_{role}_{uuid.uuid4().hex[:6]}@demanex.io",
        hashed_password=get_password_hash("TestPass123!"),
        full_name=f"RBAC {role}",
        role=role,
        is_active=True,
        permissions=default_permissions(role),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(subject=user.id)
    return user, token


def test_unauthenticated_requests_rejected():
    assert TestClient(auth_app).get("/api/v1/team").status_code == 401
    assert TestClient(crm_app).get("/api/v1/businesses").status_code == 401
    assert TestClient(scraper_app).get("/api/v1/audits/opportunities").status_code == 401
    assert TestClient(analytics_app).get("/api/v1/analytics/overview").status_code == 401
    assert TestClient(analytics_app).get("/api/v1/finance/expenses").status_code == 401


def test_register_cannot_escalate_to_admin():
    db = SessionLocal()
    email = f"escalate_{uuid.uuid4().hex[:6]}@demanex.io"
    try:
        res = TestClient(auth_app).post(
            "/api/v1/auth/register",
            json={"email": email, "password": "Password123!", "role": "admin"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["user"]["role"] == "caller"
        assert body["user"]["permissions"]["can_manage_team"] is False
    finally:
        db.query(User).filter(User.email == email).delete()
        db.commit()
        db.close()


def test_role_based_access_control():
    db = SessionLocal()
    created_ids = []
    try:
        caller, caller_tok = _make_user(db, "caller")
        dev, dev_tok = _make_user(db, "developer")
        admin, admin_tok = _make_user(db, "admin")
        created_ids = [caller.id, dev.id, admin.id]

        c_hdr = {"Authorization": f"Bearer {caller_tok}"}
        d_hdr = {"Authorization": f"Bearer {dev_tok}"}
        a_hdr = {"Authorization": f"Bearer {admin_tok}"}

        # Caller: allowed leads, blocked from team, audits, analytics, finance
        assert TestClient(crm_app).get("/api/v1/businesses", headers=c_hdr).status_code == 200
        assert TestClient(auth_app).get("/api/v1/team", headers=c_hdr).status_code == 403
        assert TestClient(scraper_app).get("/api/v1/audits/opportunities", headers=c_hdr).status_code == 403
        assert TestClient(analytics_app).get("/api/v1/analytics/overview", headers=c_hdr).status_code == 403
        assert TestClient(analytics_app).get("/api/v1/finance/expenses", headers=c_hdr).status_code == 403

        # Developer: allowed leads, audits, analytics; blocked from team & finance
        assert TestClient(crm_app).get("/api/v1/businesses", headers=d_hdr).status_code == 200
        assert TestClient(scraper_app).get("/api/v1/audits/opportunities", headers=d_hdr).status_code == 200
        assert TestClient(analytics_app).get("/api/v1/analytics/overview", headers=d_hdr).status_code == 200
        assert TestClient(auth_app).get("/api/v1/team", headers=d_hdr).status_code == 403
        assert TestClient(analytics_app).get("/api/v1/finance/expenses", headers=d_hdr).status_code == 403

        # Admin: full access
        assert TestClient(auth_app).get("/api/v1/team", headers=a_hdr).status_code == 200
        assert TestClient(analytics_app).get("/api/v1/finance/expenses", headers=a_hdr).status_code == 200
    finally:
        if created_ids:
            db.query(User).filter(User.id.in_(created_ids)).delete(synchronize_session=False)
            db.commit()
        db.close()
