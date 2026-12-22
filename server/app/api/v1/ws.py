"""WebSocket endpoints for Device Agents and Admin Console."""

import json
from datetime import datetime, timezone
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
import jwt

from app.database.session import SessionLocal
from app.models.entities import Administrator, Device, DeviceMetric, RemoteSession, SoftwareInventoryItem
from app.security.crypto import decode_access_token
from app.security.deps import authenticate_device_token
from app.services.audit_service import create_notification
from app.websocket.hub import hub

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/agent")
async def agent_websocket(ws: WebSocket, token: str | None = Query(default=None)):
    auth_header = ws.headers.get("authorization", "")
    raw_token = token
    if not raw_token and auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()

    db = SessionLocal()
    device_id: int | None = None
    device_name = "Unknown"
    try:
        device = authenticate_device_token(raw_token or "", db)
        if not device:
            await ws.close(code=4003, reason="Unauthorized device token")
            return
        device_id = device.id
        device_name = device.name
        device.status = "online"
        device.last_seen_at = datetime.now(timezone.utc)
        create_notification(
            db,
            title="Device Online",
            message=f"{device.name} ({device.hostname}) connected.",
            severity="info",
            device_id=device.id,
        )
        db.commit()
    finally:
        db.close()

    await ws.accept()
    await hub.register_agent(device_id, ws)
    await hub.broadcast_to_admins("device_online", {"device_id": device_id, "name": device_name})
    if hub.has_remote_viewers(device_id):
        await hub.send_to_agent(
            device_id,
            {"type": "remote_start", "session_uid": "resume", "admin_username": "Admin"},
        )

    try:
        while True:
            incoming = await ws.receive()
            if incoming.get("type") == "websocket.disconnect":
                break
            if incoming.get("bytes") is not None:
                await hub.forward_screen_bytes(device_id, incoming["bytes"])
                continue
            raw = incoming.get("text")
            if raw is None:
                continue
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            msg_type = msg.get("type")
            if msg_type == "heartbeat":
                db = SessionLocal()
                try:
                    dev = db.query(Device).filter(Device.id == device_id).first()
                    if dev:
                        dev.last_seen_at = datetime.now(timezone.utc)
                        dev.status = "online"
                        db.commit()
                finally:
                    db.close()
                await ws.send_text(json.dumps({"type": "heartbeat_ack"}))

            elif msg_type == "metrics":
                data = msg.get("data", {})
                db = SessionLocal()
                try:
                    dev = db.query(Device).filter(Device.id == device_id).first()
                    if dev:
                        cpu_pct = float(data.get("cpu_percent", 0.0))
                        ram_used = int(data.get("ram_used_bytes", 0))
                        ram_pct = float(data.get("ram_percent", 0.0))
                        storage_used = int(data.get("storage_used_bytes", 0))
                        storage_pct = float(data.get("storage_percent", 0.0))
                        storage_avail = int(data.get("storage_available_bytes", dev.storage_available_bytes))
                        net_sent = float(data.get("net_sent_bps", 0.0))
                        net_recv = float(data.get("net_recv_bps", 0.0))
                        uptime = int(data.get("uptime_seconds", 0))

                        metric = DeviceMetric(
                            device_id=device_id,
                            cpu_percent=cpu_pct,
                            ram_used_bytes=ram_used,
                            ram_percent=ram_pct,
                            storage_used_bytes=storage_used,
                            storage_percent=storage_pct,
                            net_sent_bps=net_sent,
                            net_recv_bps=net_recv,
                            uptime_seconds=uptime,
                        )
                        db.add(metric)
                        dev.last_seen_at = datetime.now(timezone.utc)
                        dev.status = "online"
                        dev.storage_available_bytes = storage_avail

                        reasons = []
                        if cpu_pct >= 95.0:
                            reasons.append(f"High CPU ({cpu_pct:.1f}%)")
                        if ram_pct >= 95.0:
                            reasons.append(f"High RAM ({ram_pct:.1f}%)")
                        if storage_pct >= 92.0:
                            reasons.append(f"Low Disk Space ({100 - storage_pct:.1f}% free)")
                        dev.requires_attention = len(reasons) > 0
                        dev.attention_reason = "; ".join(reasons)
                        db.commit()
                finally:
                    db.close()

                await hub.broadcast_to_admins(
                    "device_metrics",
                    {"device_id": device_id, "metrics": data},
                )

            elif msg_type == "software_inventory":
                items = msg.get("data", [])
                if isinstance(items, list):
                    db = SessionLocal()
                    try:
                        db.query(SoftwareInventoryItem).filter(
                            SoftwareInventoryItem.device_id == device_id
                        ).delete()
                        for item in items[:2000]:
                            db.add(
                                SoftwareInventoryItem(
                                    device_id=device_id,
                                    name=str(item.get("name", ""))[:200],
                                    version=str(item.get("version", ""))[:80],
                                    publisher=str(item.get("publisher", ""))[:160],
                                    install_date=str(item.get("install_date", ""))[:32],
                                    is_outdated=bool(item.get("is_outdated", False)),
                                    latest_version=str(item.get("latest_version", ""))[:80],
                                )
                            )
                        db.commit()
                    finally:
                        db.close()

            elif msg_type == "command_result":
                req_id = msg.get("request_id")
                if req_id:
                    hub.resolve_command(req_id, msg.get("result", {}))

            elif msg_type == "screen_frame":
                await hub.forward_screen_frame(device_id, msg.get("data", {}))

    except WebSocketDisconnect:
        pass
    finally:
        await hub.unregister_agent(device_id, ws)
        db = SessionLocal()
        try:
            dev = db.query(Device).filter(Device.id == device_id).first()
            if dev and not hub.is_device_online(device_id):
                dev.status = "offline"
                create_notification(
                    db,
                    title="Device Offline",
                    message=f"{dev.name} ({dev.hostname}) disconnected.",
                    severity="warning",
                    device_id=dev.id,
                )
                db.commit()
        finally:
            db.close()
        await hub.broadcast_to_admins("device_offline", {"device_id": device_id, "name": device_name})


@router.websocket("/ws/admin")
async def admin_websocket(ws: WebSocket, token: str | None = Query(default=None)):
    if not token:
        await ws.close(code=4003, reason="Missing token")
        return
    try:
        payload = decode_access_token(token)
        admin_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        await ws.close(code=4003, reason="Invalid token")
        return

    db = SessionLocal()
    try:
        admin = db.query(Administrator).filter(Administrator.id == admin_id, Administrator.is_active.is_(True)).first()
        if not admin:
            await ws.close(code=4003, reason="Inactive administrator")
            return
    finally:
        db.close()

    await ws.accept()
    await hub.register_admin(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unregister_admin(ws)


@router.websocket("/ws/remote/{session_uid}")
async def remote_desktop_websocket(
    ws: WebSocket,
    session_uid: str,
    token: str | None = Query(default=None),
):
    if not token:
        await ws.close(code=4003, reason="Missing token")
        return
    try:
        payload = decode_access_token(token)
        admin_id = int(payload["sub"])
        role = payload.get("role", "")
        perms = payload.get("perms", [])
        if role != "super_admin" and "remote:session" not in perms:
            await ws.close(code=4003, reason="Missing remote:session permission")
            return
    except (jwt.PyJWTError, KeyError, ValueError):
        await ws.close(code=4003, reason="Invalid token")
        return

    db = SessionLocal()
    admin_username = "Admin"
    try:
        admin = db.query(Administrator).filter(Administrator.id == admin_id, Administrator.is_active.is_(True)).first()
        session = db.query(RemoteSession).filter(RemoteSession.session_uid == session_uid, RemoteSession.status == "active").first()
        if not admin or not session:
            await ws.close(code=4004, reason="Active remote session not found")
            return
        device_id = session.device_id
        admin_username = admin.username
    finally:
        db.close()

    await ws.accept()
    await hub.register_remote_viewer(device_id, session_uid, ws)
    await hub.send_to_agent(
        device_id,
        {"type": "remote_start", "session_uid": session_uid, "admin_username": admin_username},
    )
    try:
        while True:
            raw = await ws.receive_text()
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "request_keyframe":
                await hub.send_to_agent(
                    device_id,
                    {"type": "remote_start", "session_uid": session_uid, "admin_username": admin_username},
                )
            elif event.get("type") == "quality":
                await hub.send_to_agent(
                    device_id,
                    {
                        "type": "remote_quality",
                        "max_width": int(event.get("max_width", 1440)),
                        "quality": int(event.get("quality", 72)),
                    },
                )
            else:
                await hub.send_to_agent(
                    device_id,
                    {"type": "remote_input", "session_uid": session_uid, "event": event},
                )
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unregister_remote_viewer(device_id, session_uid, ws)
        if not hub.has_remote_viewers(device_id):
            await hub.send_to_agent(device_id, {"type": "remote_stop", "session_uid": session_uid})
