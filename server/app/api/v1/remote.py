"""Authorized Remote Desktop session management (MeshCentral integration)."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.entities import Administrator, Device, RemoteSession
from app.security.deps import CurrentAdmin, require_permission
from app.services.audit_service import create_notification, record_audit
from app.websocket.hub import hub

router = APIRouter(prefix="/remote", tags=["Remote Desktop"])


@router.get("/config")
def get_remote_config(_current: CurrentAdmin = Depends(require_permission("remote:session"))):
    settings = get_settings()
    return {
        "engine": "meshcentral",
        "enabled": settings.meshcentral_enabled,
        "meshcentral_url": settings.meshcentral_url,
    }


@router.get("/sessions")
def list_remote_sessions(
    device_id: Optional[int] = Query(default=None),
    _current: CurrentAdmin = Depends(require_permission("remote:session")),
    db: Session = Depends(get_db),
):
    q = db.query(RemoteSession).order_by(RemoteSession.started_at.desc())
    if device_id is not None:
        q = q.filter(RemoteSession.device_id == device_id)
    sessions = q.limit(100).all()

    admin_map = {a.id: a.username for a in db.query(Administrator).all()}
    device_map = {d.id: d.name for d in db.query(Device).all()}
    return [
        {
            "id": s.id,
            "session_uid": s.session_uid,
            "device_id": s.device_id,
            "device_name": device_map.get(s.device_id, f"Device #{s.device_id}"),
            "admin_username": admin_map.get(s.admin_id, "unknown"),
            "engine": s.engine,
            "status": s.status,
            "session_url": s.session_url,
            "started_at": s.started_at,
            "ended_at": s.ended_at,
            "termination_reason": s.termination_reason,
        }
        for s in sessions
    ]


@router.post("/{device_id}/start")
async def start_remote_session(
    device_id: int,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("remote:session")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device or device.registration_status != "approved":
        raise HTTPException(status_code=404, detail="Approved device not found")
    if not hub.is_device_online(device.id):
        raise HTTPException(status_code=503, detail="Device is offline")

    settings = get_settings()
    session_uid = str(uuid.uuid4())
    base_url = settings.meshcentral_url.rstrip("/")
    session_url = f"{base_url}/?viewmode=11&node={device.device_uid}" if settings.meshcentral_enabled else ""

    # Notify the remote device user transparently
    try:
        await hub.send_command(
            device.id,
            "session_banner",
            {"admin_username": current.username, "state": "started"},
            timeout=10.0,
        )
    except Exception:
        pass

    session = RemoteSession(
        session_uid=session_uid,
        device_id=device.id,
        admin_id=current.id,
        engine="meshcentral",
        status="active",
        session_url=session_url,
    )
    db.add(session)
    record_audit(
        db,
        action_type="remote_session_started",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device.id,
        ip_address=request.client.host if request.client else "",
        metadata={"session_uid": session_uid, "engine": "meshcentral"},
    )
    create_notification(
        db,
        title="Remote Desktop Session Started",
        message=f"{current.username} started an authorized remote session on {device.name}.",
        severity="info",
        device_id=device.id,
    )
    db.commit()
    return {
        "session_uid": session_uid,
        "status": "active",
        "engine": "meshcentral",
        "meshcentral_enabled": settings.meshcentral_enabled,
        "session_url": session_url,
    }


@router.post("/sessions/{session_uid}/end")
async def end_remote_session(
    session_uid: str,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("remote:session")),
    db: Session = Depends(get_db),
):
    session = db.query(RemoteSession).filter(RemoteSession.session_uid == session_uid).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.status == "active":
        session.status = "ended"
        session.ended_at = datetime.now(timezone.utc)
        session.termination_reason = f"Terminated by {current.username}"
        if hub.is_device_online(session.device_id):
            try:
                await hub.send_command(
                    session.device_id,
                    "session_banner",
                    {"admin_username": current.username, "state": "ended"},
                    timeout=5.0,
                )
            except Exception:
                pass
        record_audit(
            db,
            action_type="remote_session_ended",
            admin_id=current.id,
            admin_username=current.username,
            device_id=session.device_id,
            ip_address=request.client.host if request.client else "",
            metadata={"session_uid": session_uid},
        )
        db.commit()

    return {"session_uid": session_uid, "status": session.status, "ended_at": session.ended_at}
