"""Device enrollment, approval, inventory, and credential management endpoints."""

import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.entities import (
    Device,
    DeviceCredential,
    DeviceGroup,
    DeviceMetric,
    GroupMembership,
    ServerSetting,
)
from app.schemas.devices import (
    DeviceClaimRequest,
    DeviceClaimResponse,
    DeviceEnrollRequest,
    DeviceEnrollResponse,
    DeviceMetricSummary,
    DeviceResponse,
    DeviceUpdateRequest,
)
from app.security.crypto import (
    decrypt_secret,
    encrypt_secret,
    generate_secure_token,
    hash_token,
)
from app.security.deps import CurrentAdmin, require_permission
from app.services.audit_service import create_notification, record_audit
from app.websocket.hub import hub

router = APIRouter(prefix="/devices", tags=["Devices"])


def _to_device_response(db: Session, device: Device) -> DeviceResponse:
    try:
        net_info = json.loads(device.network_info_json or "{}")
    except json.JSONDecodeError:
        net_info = {}

    groups = [
        gm.group.name
        for gm in db.query(GroupMembership)
        .join(DeviceGroup, GroupMembership.group_id == DeviceGroup.id)
        .filter(GroupMembership.device_id == device.id)
        .all()
        if gm.group
    ]

    latest = (
        db.query(DeviceMetric)
        .filter(DeviceMetric.device_id == device.id)
        .order_by(DeviceMetric.recorded_at.desc())
        .first()
    )
    latest_summary = (
        DeviceMetricSummary(
            cpu_percent=latest.cpu_percent,
            ram_used_bytes=latest.ram_used_bytes,
            ram_percent=latest.ram_percent,
            storage_used_bytes=latest.storage_used_bytes,
            storage_percent=latest.storage_percent,
            net_sent_bps=latest.net_sent_bps,
            net_recv_bps=latest.net_recv_bps,
            uptime_seconds=latest.uptime_seconds,
            recorded_at=latest.recorded_at,
        )
        if latest
        else None
    )

    return DeviceResponse(
        id=device.id,
        device_uid=device.device_uid,
        name=device.name,
        description=device.description,
        hostname=device.hostname,
        os_name=device.os_name,
        os_version=device.os_version,
        cpu_model=device.cpu_model,
        cpu_cores=device.cpu_cores,
        ram_total_bytes=device.ram_total_bytes,
        storage_total_bytes=device.storage_total_bytes,
        storage_available_bytes=device.storage_available_bytes,
        network_info=net_info,
        agent_version=device.agent_version,
        status="online" if hub.is_device_online(device.id) else device.status,
        registration_status=device.registration_status,
        requires_attention=device.requires_attention,
        attention_reason=device.attention_reason,
        auto_remote_enabled=bool(device.auto_remote_enabled),
        last_seen_at=device.last_seen_at,
        approved_at=device.approved_at,
        created_at=device.created_at,
        groups=groups,
        latest_metric=latest_summary,
    )


@router.post("/enroll", response_model=DeviceEnrollResponse, status_code=status.HTTP_201_CREATED)
async def enroll_device(payload: DeviceEnrollRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    expected_code = settings.enrollment_code
    if not expected_code:
        row = db.query(ServerSetting).filter(ServerSetting.key == "enrollment_code").first()
        if row:
            try:
                expected_code = str(json.loads(row.value_json) or "")
            except Exception:
                expected_code = ""
    if expected_code:
        supplied = payload.enrollment_code or ""
        if not hmac.compare_digest(supplied, expected_code):
            raise HTTPException(status_code=403, detail="Invalid organization enrollment code")

    device_uid = payload.device_uid or f"nx-{uuid.uuid4().hex[:16]}"
    existing = db.query(Device).filter(Device.device_uid == device_uid).first()
    if existing and existing.registration_status == "approved":
        raise HTTPException(
            status_code=409,
            detail="Device UID is already registered and approved",
        )

    claim_secret = generate_secure_token(32)
    claim_hash = hash_token(claim_secret)

    if existing:
        device = existing
        device.name = payload.name
        device.hostname = payload.hostname
        device.os_name = payload.os_name
        device.os_version = payload.os_version
        device.cpu_model = payload.cpu_model
        device.cpu_cores = payload.cpu_cores
        device.ram_total_bytes = payload.ram_total_bytes
        device.storage_total_bytes = payload.storage_total_bytes
        device.storage_available_bytes = payload.storage_available_bytes
        device.network_info_json = json.dumps(payload.network_info)
        device.agent_version = payload.agent_version
        device.registration_status = "pending"
        device.claim_secret_hash = claim_hash
        device.pending_token_encrypted = None
    else:
        device = Device(
            device_uid=device_uid,
            name=payload.name,
            hostname=payload.hostname,
            os_name=payload.os_name,
            os_version=payload.os_version,
            cpu_model=payload.cpu_model,
            cpu_cores=payload.cpu_cores,
            ram_total_bytes=payload.ram_total_bytes,
            storage_total_bytes=payload.storage_total_bytes,
            storage_available_bytes=payload.storage_available_bytes,
            network_info_json=json.dumps(payload.network_info),
            agent_version=payload.agent_version,
            status="offline",
            registration_status="pending",
            claim_secret_hash=claim_hash,
        )
        db.add(device)
        db.flush()

    record_audit(
        db,
        action_type="device_enrollment_requested",
        device_id=device.id,
        ip_address=request.client.host if request.client else "",
        metadata={"device_uid": device.device_uid, "hostname": device.hostname},
    )
    create_notification(
        db,
        title="New Device Enrollment Request",
        message=f"{device.name} ({device.hostname}) is awaiting administrator approval.",
        severity="warning",
        device_id=device.id,
    )
    db.commit()

    await hub.broadcast_to_admins(
        "enrollment_requested",
        {"device_id": device.id, "device_uid": device.device_uid, "name": device.name, "hostname": device.hostname},
    )

    return DeviceEnrollResponse(
        device_id=device.id,
        device_uid=device.device_uid,
        registration_status=device.registration_status,
        claim_secret=claim_secret,
    )


@router.post("/enroll/{device_uid}/claim", response_model=DeviceClaimResponse)
def claim_device_token(device_uid: str, payload: DeviceClaimRequest, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.device_uid == device_uid).first()
    if not device or not device.claim_secret_hash:
        raise HTTPException(status_code=404, detail="Enrollment request not found")

    if hash_token(payload.claim_secret) != device.claim_secret_hash:
        raise HTTPException(status_code=403, detail="Invalid claim secret")

    if device.registration_status == "pending":
        return DeviceClaimResponse(
            device_id=device.id,
            device_uid=device.device_uid,
            registration_status="pending",
            device_token=None,
        )

    if device.registration_status != "approved":
        return DeviceClaimResponse(
            device_id=device.id,
            device_uid=device.device_uid,
            registration_status=device.registration_status,
            device_token=None,
        )

    if not device.pending_token_encrypted:
        raise HTTPException(status_code=410, detail="Device token has already been claimed")

    raw_token = decrypt_secret(device.pending_token_encrypted)
    device.pending_token_encrypted = None
    device.claim_secret_hash = None
    db.commit()

    return DeviceClaimResponse(
        device_id=device.id,
        device_uid=device.device_uid,
        registration_status="approved",
        device_token=raw_token,
    )


@router.get("", response_model=List[DeviceResponse])
def list_devices(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    registration_status: Optional[str] = Query(default=None),
    group_id: Optional[int] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    _current: CurrentAdmin = Depends(require_permission("devices:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Device)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Device.name.ilike(like))
            | (Device.hostname.ilike(like))
            | (Device.device_uid.ilike(like))
            | (Device.cpu_model.ilike(like))
        )
    if status_filter:
        q = q.filter(Device.status == status_filter)
    if registration_status:
        q = q.filter(Device.registration_status == registration_status)
    if group_id is not None:
        q = q.join(GroupMembership, GroupMembership.device_id == Device.id).filter(
            GroupMembership.group_id == group_id
        )

    sort_col = getattr(Device, sort_by, Device.created_at)
    q = q.order_by(asc(sort_col) if sort_dir == "asc" else desc(sort_col))
    devices = q.all()
    return [_to_device_response(db, d) for d in devices]


@router.get("/{device_id}", response_model=DeviceResponse)
def get_device(
    device_id: int,
    _current: CurrentAdmin = Depends(require_permission("devices:read")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return _to_device_response(db, device)


@router.patch("/{device_id}", response_model=DeviceResponse)
def update_device(
    device_id: int,
    payload: DeviceUpdateRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    if payload.name is not None:
        device.name = payload.name
    if payload.description is not None:
        device.description = payload.description
    if payload.auto_remote_enabled is not None:
        device.auto_remote_enabled = payload.auto_remote_enabled

    record_audit(
        db,
        action_type="device_updated",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device.id,
        ip_address=request.client.host if request.client else "",
        metadata={"name": device.name, "description": device.description},
    )
    db.commit()
    db.refresh(device)
    return _to_device_response(db, device)


@router.post("/{device_id}/approve", response_model=DeviceResponse)
async def approve_device(
    device_id: int,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("devices:approve")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    # Revoke any prior credentials
    for cred in device.credentials:
        if not cred.is_revoked:
            cred.is_revoked = True
            cred.revoked_at = datetime.now(timezone.utc)

    raw_token = generate_secure_token(48)
    cred = DeviceCredential(
        device_id=device.id,
        token_hash=hash_token(raw_token),
        fingerprint=device.device_uid,
        is_revoked=False,
    )
    db.add(cred)

    device.registration_status = "approved"
    device.approved_by = current.id
    device.approved_at = datetime.now(timezone.utc)
    device.pending_token_encrypted = encrypt_secret(raw_token)

    record_audit(
        db,
        action_type="device_approved",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device.id,
        ip_address=request.client.host if request.client else "",
        metadata={"device_uid": device.device_uid},
    )
    create_notification(
        db,
        title="Device Approved",
        message=f"{device.name} has been approved for management.",
        severity="success",
        device_id=device.id,
    )
    db.commit()
    db.refresh(device)
    await hub.broadcast_to_admins("device_approved", {"device_id": device.id})
    return _to_device_response(db, device)


@router.post("/{device_id}/reject", response_model=DeviceResponse)
def reject_device(
    device_id: int,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("devices:approve")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    device.registration_status = "rejected"
    device.pending_token_encrypted = None
    record_audit(
        db,
        action_type="device_rejected",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device.id,
        ip_address=request.client.host if request.client else "",
    )
    db.commit()
    db.refresh(device)
    return _to_device_response(db, device)


@router.post("/{device_id}/revoke", response_model=DeviceResponse)
async def revoke_device(
    device_id: int,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("devices:delete")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    now = datetime.now(timezone.utc)
    for cred in device.credentials:
        if not cred.is_revoked:
            cred.is_revoked = True
            cred.revoked_at = now

    device.registration_status = "revoked"
    device.status = "offline"
    device.pending_token_encrypted = None

    await hub.disconnect_device(device.id, reason="Credentials revoked by administrator")
    record_audit(
        db,
        action_type="device_credentials_revoked",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device.id,
        ip_address=request.client.host if request.client else "",
    )
    create_notification(
        db,
        title="Device Credentials Revoked",
        message=f"Credentials for {device.name} were revoked.",
        severity="warning",
        device_id=device.id,
    )
    db.commit()
    db.refresh(device)
    return _to_device_response(db, device)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: int,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("devices:delete")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    await hub.disconnect_device(device.id, reason="Device removed from management")
    record_audit(
        db,
        action_type="device_removed",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=request.client.host if request.client else "",
        metadata={"device_uid": device.device_uid, "name": device.name},
    )
    db.delete(device)
    db.commit()
