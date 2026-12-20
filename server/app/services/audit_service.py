"""Audit logging and notification services."""

import json
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, Notification


def record_audit(
    db: Session,
    action_type: str,
    result: str = "success",
    admin_id: Optional[int] = None,
    admin_username: str = "system",
    device_id: Optional[int] = None,
    ip_address: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        admin_id=admin_id,
        admin_username=admin_username,
        device_id=device_id,
        action_type=action_type,
        result=result,
        ip_address=ip_address,
        metadata_json=json.dumps(metadata or {}),
    )
    db.add(entry)
    db.flush()
    return entry


def create_notification(
    db: Session,
    title: str,
    message: str,
    severity: str = "info",
    admin_id: Optional[int] = None,
    device_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        admin_id=admin_id,
        device_id=device_id,
        severity=severity,
        title=title,
        message=message,
    )
    db.add(notif)
    db.flush()
    return notif
