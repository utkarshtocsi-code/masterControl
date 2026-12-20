"""Tests for authentication, RBAC, MFA, and lockout."""

import os
import sys
from pathlib import Path

import pyotp
import pytest
from fastapi.testclient import TestClient

# Ensure server/ is on sys.path and use an isolated test DB
SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

os.environ["DATABASE_URL"] = "sqlite:///./test_nexus_auth.db"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-chars-long"

from app.database.seed import seed_rbac  # noqa: E402
from app.database.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_rbac(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


def test_setup_login_mfa_and_refresh():
    with TestClient(app) as client:
        # 1. Needs setup
        r = client.get("/api/v1/auth/setup-status")
        assert r.status_code == 200
        assert r.json()["needs_setup"] is True

        # 2. Initial setup creates super_admin
        r = client.post(
            "/api/v1/auth/setup",
            json={
                "username": "nexus_root",
                "email": "root@example.com",
                "full_name": "Root Admin",
                "password": "StrongPassword!234",
            },
        )
        assert r.status_code == 201
        assert r.json()["role"] == "super_admin"

        # 3. Second setup attempt is blocked
        r = client.post(
            "/api/v1/auth/setup",
            json={
                "username": "attacker",
                "email": "a@b.com",
                "password": "StrongPassword!234",
            },
        )
        assert r.status_code == 403

        # 4. Login
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "nexus_root", "password": "StrongPassword!234"},
        )
        assert r.status_code == 200
        tokens = r.json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        # 5. Enroll MFA
        r = client.post("/api/v1/auth/mfa/enroll", headers=headers)
        assert r.status_code == 200
        secret = r.json()["secret"]
        code = pyotp.TOTP(secret).now()

        r = client.post("/api/v1/auth/mfa/verify", headers=headers, json={"code": code})
        assert r.status_code == 200
        assert r.json()["mfa_enabled"] is True

        # 6. Login now requires MFA
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "nexus_root", "password": "StrongPassword!234"},
        )
        assert r.status_code == 401
        assert r.json()["detail"] == "MFA_REQUIRED"

        # 7. Login with valid TOTP succeeds
        r = client.post(
            "/api/v1/auth/login",
            json={
                "username": "nexus_root",
                "password": "StrongPassword!234",
                "totp_code": pyotp.TOTP(secret).now(),
            },
        )
        assert r.status_code == 200
        new_refresh = r.json()["refresh_token"]

        # 8. Refresh rotates token
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
        assert r.status_code == 200
        rotated_refresh = r.json()["refresh_token"]
        assert rotated_refresh != new_refresh

        # 9. Old refresh token is rejected
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
        assert r.status_code == 401
