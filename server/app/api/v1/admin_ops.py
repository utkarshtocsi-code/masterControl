"""Device Groups, Audit Logs, Notifications, and Server Settings endpoints."""

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import (
    AuditLog,
    Device,
    DeviceGroup,
    GroupMembership,
    Notification,
    ServerSetting,
)
from app.security.deps import CurrentAdmin, require_permission
from app.services.audit_service import record_audit
from app.websocket.hub import hub

router = APIRouter(tags=["Administration"])


class GroupCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=255)


class BulkPowerRequest(BaseModel):
    action: str = Field(pattern=r"^(restart|shutdown)$")
    delay_seconds: int = Field(default=30, ge=5, le=3600)


class SettingsUpdateRequest(BaseModel):
    settings: Dict[str, Any]


# --- Device Groups ---
@router.get("/groups")
def list_groups(
    _current: CurrentAdmin = Depends(require_permission("devices:read")),
    db: Session = Depends(get_db),
):
    groups = db.query(DeviceGroup).order_by(DeviceGroup.name.asc()).all()
    result = []
    for g in groups:
        members = (
            db.query(Device)
            .join(GroupMembership, GroupMembership.device_id == Device.id)
            .filter(GroupMembership.group_id == g.id)
            .all()
        )
        online_count = sum(1 for d in members if hub.is_device_online(d.id) or d.status == "online")
        result.append(
            {
                "id": g.id,
                "name": g.name,
                "description": g.description,
                "device_count": len(members),
                "online_count": online_count,
                "device_ids": [d.id for d in members],
                "created_at": g.created_at,
            }
        )
    return result


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    if db.query(DeviceGroup).filter(DeviceGroup.name == payload.name).first():
        raise HTTPException(status_code=409, detail="Group name already exists")
    group = DeviceGroup(name=payload.name, description=payload.description)
    db.add(group)
    db.flush()
    record_audit(
        db,
        action_type="group_created",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=request.client.host if request.client else "",
        metadata={"group_id": group.id, "name": group.name},
    )
    db.commit()
    return {"id": group.id, "name": group.name, "description": group.description}


@router.patch("/groups/{group_id}")
def rename_group(
    group_id: int,
    payload: GroupCreateRequest,
    current: CurrentAdmin = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    group = db.query(DeviceGroup).filter(DeviceGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    group.name = payload.name
    group.description = payload.description
    db.commit()
    return {"id": group.id, "name": group.name, "description": group.description}


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: int,
    current: CurrentAdmin = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    group = db.query(DeviceGroup).filter(DeviceGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    db.delete(group)
    db.commit()


@router.post("/groups/{group_id}/devices/{device_id}")
def add_device_to_group(
    group_id: int,
    device_id: int,
    current: CurrentAdmin = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(GroupMembership)
        .filter(GroupMembership.group_id == group_id, GroupMembership.device_id == device_id)
        .first()
    )
    if not existing:
        db.add(GroupMembership(group_id=group_id, device_id=device_id))
        db.commit()
    return {"status": "added"}


@router.delete("/groups/{group_id}/devices/{device_id}")
def remove_device_from_group(
    group_id: int,
    device_id: int,
    current: CurrentAdmin = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    db.query(GroupMembership).filter(
        GroupMembership.group_id == group_id, GroupMembership.device_id == device_id
    ).delete()
    db.commit()
    return {"status": "removed"}


@router.post("/groups/{group_id}/bulk-power")
async def group_bulk_power(
    group_id: int,
    payload: BulkPowerRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("power:manage")),
    db: Session = Depends(get_db),
):
    members = (
        db.query(Device)
        .join(GroupMembership, GroupMembership.device_id == Device.id)
        .filter(GroupMembership.group_id == group_id)
        .all()
    )
    results = []
    for dev in members:
        try:
            await hub.send_command(
                dev.id,
                "power_action",
                {"action": payload.action, "delay_seconds": payload.delay_seconds},
                timeout=10.0,
            )
            results.append({"device_id": dev.id, "name": dev.name, "status": "scheduled"})
        except Exception as exc:
            results.append({"device_id": dev.id, "name": dev.name, "status": f"failed: {exc}"})

    record_audit(
        db,
        action_type=f"group_bulk_{payload.action}",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=request.client.host if request.client else "",
        metadata={"group_id": group_id, "results": results},
    )
    db.commit()
    return {"results": results}


# --- Audit Logs ---
@router.get("/audit-logs")
def list_audit_logs(
    search: Optional[str] = Query(default=None),
    action_type: Optional[str] = Query(default=None),
    device_id: Optional[int] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    _current: CurrentAdmin = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog).order_by(AuditLog.timestamp.desc())
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (AuditLog.admin_username.ilike(like))
            | (AuditLog.action_type.ilike(like))
            | (AuditLog.metadata_json.ilike(like))
        )
    if action_type:
        q = q.filter(AuditLog.action_type == action_type)
    if device_id is not None:
        q = q.filter(AuditLog.device_id == device_id)

    logs = q.limit(limit).all()
    return [
        {
            "id": l.id,
            "timestamp": l.timestamp,
            "admin_username": l.admin_username,
            "device_id": l.device_id,
            "action_type": l.action_type,
            "result": l.result,
            "ip_address": l.ip_address,
            "metadata": json.loads(l.metadata_json or "{}"),
        }
        for l in logs
    ]


@router.get("/audit-logs/export")
def export_audit_logs(
    _current: CurrentAdmin = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(5000).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "timestamp", "admin_username", "device_id", "action_type", "result", "ip_address", "metadata"])
    for l in logs:
        writer.writerow([l.id, l.timestamp.isoformat(), l.admin_username, l.device_id, l.action_type, l.result, l.ip_address, l.metadata_json])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="nexus_audit_logs.csv"'},
    )


# --- Notifications ---
@router.get("/notifications")
def list_notifications(
    unread_only: bool = Query(default=False),
    _current: CurrentAdmin = Depends(require_permission("devices:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).order_by(Notification.created_at.desc())
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    rows = q.limit(100).all()
    return [
        {
            "id": n.id,
            "device_id": n.device_id,
            "severity": n.severity,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    _current: CurrentAdmin = Depends(require_permission("devices:read")),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notif_id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"status": "ok"}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    _current: CurrentAdmin = Depends(require_permission("devices:read")),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"status": "ok"}


# --- Server Settings ---
@router.get("/settings")
def get_server_settings(
    _current: CurrentAdmin = Depends(require_permission("settings:manage")),
    db: Session = Depends(get_db),
):
    rows = db.query(ServerSetting).all()
    return {r.key: json.loads(r.value_json) for r in rows}


@router.put("/settings")
def update_server_settings(
    payload: SettingsUpdateRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("settings:manage")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    for k, v in payload.settings.items():
        row = db.query(ServerSetting).filter(ServerSetting.key == k).first()
        if row:
            row.value_json = json.dumps(v)
            row.updated_at = now
            row.updated_by = current.id
        else:
            db.add(
                ServerSetting(
                    key=k,
                    value_json=json.dumps(v),
                    updated_at=now,
                    updated_by=current.id,
                )
            )
    record_audit(
        db,
        action_type="settings_updated",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=request.client.host if request.client else "",
        metadata={"keys": list(payload.settings.keys())},
    )
    db.commit()
    return {"status": "saved"}
