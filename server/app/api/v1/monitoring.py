"""Dashboard overview and real-time/historical system monitoring endpoints."""

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import AuditLog, Device, DeviceMetric
from app.security.deps import CurrentAdmin, require_permission
from app.websocket.hub import hub

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/overview")
def get_dashboard_overview(
    _current: CurrentAdmin = Depends(require_permission("monitoring:read")),
    db: Session = Depends(get_db),
):
    devices = db.query(Device).all()
    total_devices = len(devices)
    online_devices = sum(
        1 for d in devices if hub.is_device_online(d.id) or d.status == "online"
    )
    offline_devices = total_devices - online_devices
    pending_devices = sum(1 for d in devices if d.registration_status == "pending")
    attention_devices = sum(1 for d in devices if d.requires_attention)

    total_storage = sum(d.storage_total_bytes for d in devices)
    available_storage = sum(d.storage_available_bytes for d in devices)

    cpu_vals = []
    ram_vals = []
    for d in devices:
        m = (
            db.query(DeviceMetric)
            .filter(DeviceMetric.device_id == d.id)
            .order_by(DeviceMetric.recorded_at.desc())
            .first()
        )
        if m:
            cpu_vals.append(m.cpu_percent)
            ram_vals.append(m.ram_percent)

    avg_cpu = round(sum(cpu_vals) / len(cpu_vals), 2) if cpu_vals else 0.0
    avg_ram = round(sum(ram_vals) / len(ram_vals), 2) if ram_vals else 0.0

    recent_logs = (
        db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10).all()
    )

    return {
        "total_devices": total_devices,
        "online_devices": online_devices,
        "offline_devices": offline_devices,
        "pending_devices": pending_devices,
        "attention_devices": attention_devices,
        "avg_cpu_percent": avg_cpu,
        "avg_ram_percent": avg_ram,
        "storage_total_bytes": total_storage,
        "storage_available_bytes": available_storage,
        "recent_activities": [
            {
                "id": log.id,
                "timestamp": log.timestamp,
                "admin_username": log.admin_username,
                "device_id": log.device_id,
                "action_type": log.action_type,
                "result": log.result,
            }
            for log in recent_logs
        ],
    }


@router.get("/devices/{device_id}/metrics")
def get_device_metrics(
    device_id: int,
    hours: int = Query(default=24, ge=1, le=168),
    limit: int = Query(default=200, ge=1, le=2000),
    _current: CurrentAdmin = Depends(require_permission("monitoring:read")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = (
        db.query(DeviceMetric)
        .filter(DeviceMetric.device_id == device_id, DeviceMetric.recorded_at >= since)
        .order_by(DeviceMetric.recorded_at.asc())
        .limit(limit)
        .all()
    )
    return [
        {
            "cpu_percent": r.cpu_percent,
            "ram_used_bytes": r.ram_used_bytes,
            "ram_percent": r.ram_percent,
            "storage_used_bytes": r.storage_used_bytes,
            "storage_percent": r.storage_percent,
            "net_sent_bps": r.net_sent_bps,
            "net_recv_bps": r.net_recv_bps,
            "uptime_seconds": r.uptime_seconds,
            "recorded_at": r.recorded_at,
        }
        for r in rows
    ]


@router.get("/devices/{device_id}/metrics/export")
def export_device_metrics_csv(
    device_id: int,
    hours: int = Query(default=24, ge=1, le=168),
    _current: CurrentAdmin = Depends(require_permission("monitoring:read")),
    db: Session = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = (
        db.query(DeviceMetric)
        .filter(DeviceMetric.device_id == device_id, DeviceMetric.recorded_at >= since)
        .order_by(DeviceMetric.recorded_at.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["recorded_at", "cpu_percent", "ram_percent", "storage_percent", "net_sent_bps", "net_recv_bps", "uptime_seconds"]
    )
    for r in rows:
        writer.writerow(
            [r.recorded_at.isoformat(), r.cpu_percent, r.ram_percent, r.storage_percent, r.net_sent_bps, r.net_recv_bps, r.uptime_seconds]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="device_{device_id}_metrics.csv"'},
    )
