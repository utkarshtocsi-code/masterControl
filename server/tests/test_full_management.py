"""Tests for monitoring overview, device groups, remote sessions, audit logs, and settings."""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

os.environ["DATABASE_URL"] = "sqlite:///./test_nexus_full.db"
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


def test_groups_remote_audit_and_settings():
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/setup",
            json={
                "username": "root",
                "email": "root@example.com",
                "password": "StrongPassword!234",
            },
        )
        token = client.post(
            "/api/v1/auth/login",
            json={"username": "root", "password": "StrongPassword!234"},
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Enroll & approve 1 device
        enroll = client.post(
            "/api/v1/devices/enroll",
            json={"name": "Dev-01", "hostname": "DEV-01"},
        ).json()
        dev_id = enroll["device_id"]
        client.post(f"/api/v1/devices/{dev_id}/approve", headers=headers)
        dev_token = client.post(
            f"/api/v1/devices/enroll/{enroll['device_uid']}/claim",
            json={"claim_secret": enroll["claim_secret"]},
        ).json()["device_token"]

        # Create group & add device
        g = client.post(
            "/api/v1/groups",
            headers=headers,
            json={"name": "Office Laptops", "description": "Primary fleet"},
        )
        assert g.status_code == 201
        gid = g.json()["id"]
        r = client.post(f"/api/v1/groups/{gid}/devices/{dev_id}", headers=headers)
        assert r.status_code == 200

        # Connect agent & start/end remote session
        with client.websocket_connect(f"/ws/agent?token={dev_token}"):
            sr = client.post(f"/api/v1/remote/{dev_id}/start", headers=headers)
            assert sr.status_code == 200
            session_uid = sr.json()["session_uid"]

            er = client.post(f"/api/v1/remote/sessions/{session_uid}/end", headers=headers)
            assert er.status_code == 200
            assert er.json()["status"] == "ended"

        # Overview
        ov = client.get("/api/v1/monitoring/overview", headers=headers)
        assert ov.status_code == 200
        assert ov.json()["total_devices"] == 1

        # Audit logs & CSV export
        logs = client.get("/api/v1/audit-logs", headers=headers)
        assert logs.status_code == 200
        assert len(logs.json()) >= 4

        csv_resp = client.get("/api/v1/audit-logs/export", headers=headers)
        assert csv_resp.status_code == 200
        assert "action_type" in csv_resp.text

        # Settings
        s_put = client.put(
            "/api/v1/settings",
            headers=headers,
            json={"settings": {"server_display_name": "NEXUS Prod"}},
        )
        assert s_put.status_code == 200
        s_get = client.get("/api/v1/settings", headers=headers)
        assert s_get.json()["server_display_name"] == "NEXUS Prod"
