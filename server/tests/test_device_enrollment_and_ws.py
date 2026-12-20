"""Integration tests for device enrollment, approval, token claim, and WebSocket communication."""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

os.environ["DATABASE_URL"] = "sqlite:///./test_nexus_devices.db"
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


def test_device_enrollment_approval_ws_and_revocation():
    with TestClient(app) as client:
        # Setup admin
        client.post(
            "/api/v1/auth/setup",
            json={
                "username": "admin",
                "email": "admin@example.com",
                "password": "StrongPassword!234",
            },
        )
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "StrongPassword!234"},
        )
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # 1. Device requests enrollment
        r = client.post(
            "/api/v1/devices/enroll",
            json={
                "name": "Laptop-Alpha",
                "hostname": "LAPTOP-ALPHA",
                "os_name": "Windows",
                "os_version": "11 Pro",
                "cpu_model": "Intel Core i7",
                "cpu_cores": 8,
                "ram_total_bytes": 16 * 1024**3,
                "storage_total_bytes": 512 * 1024**3,
                "storage_available_bytes": 250 * 1024**3,
            },
        )
        assert r.status_code == 201
        enroll = r.json()
        device_id = enroll["device_id"]
        device_uid = enroll["device_uid"]
        claim_secret = enroll["claim_secret"]

        # 2. Claim before approval returns pending & no token
        r = client.post(
            f"/api/v1/devices/enroll/{device_uid}/claim",
            json={"claim_secret": claim_secret},
        )
        assert r.status_code == 200
        assert r.json()["registration_status"] == "pending"
        assert r.json()["device_token"] is None

        # 3. Admin approves device
        r = client.post(f"/api/v1/devices/{device_id}/approve", headers=headers)
        assert r.status_code == 200
        assert r.json()["registration_status"] == "approved"

        # 4. Agent claims token
        r = client.post(
            f"/api/v1/devices/enroll/{device_uid}/claim",
            json={"claim_secret": claim_secret},
        )
        assert r.status_code == 200
        device_token = r.json()["device_token"]
        assert device_token is not None

        # 5. Agent connects over WebSocket and sends metrics
        with client.websocket_connect(f"/ws/agent?token={device_token}") as ws:
            ws.send_json(
                {
                    "type": "metrics",
                    "data": {
                        "cpu_percent": 22.5,
                        "ram_used_bytes": 8 * 1024**3,
                        "ram_percent": 50.0,
                        "storage_used_bytes": 262 * 1024**3,
                        "storage_available_bytes": 250 * 1024**3,
                        "storage_percent": 51.2,
                        "net_sent_bps": 1024.0,
                        "net_recv_bps": 4096.0,
                        "uptime_seconds": 3600,
                    },
                }
            )
            ws.send_json({"type": "heartbeat"})
            ack = ws.receive_json()
            assert ack["type"] == "heartbeat_ack"

            # Verify device shows online & has latest metric
            dev_resp = client.get(f"/api/v1/devices/{device_id}", headers=headers)
            assert dev_resp.status_code == 200
            dev_data = dev_resp.json()
            assert dev_data["status"] == "online"
            assert dev_data["latest_metric"]["cpu_percent"] == 22.5

        # 6. Admin revokes credentials
        r = client.post(f"/api/v1/devices/{device_id}/revoke", headers=headers)
        assert r.status_code == 200
        assert r.json()["registration_status"] == "revoked"
