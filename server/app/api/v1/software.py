"""Software inventory and approved package management endpoints."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import SoftwareInventoryItem, SoftwareOperation
from app.security.deps import CurrentAdmin, require_permission
from app.services.audit_service import create_notification, record_audit
from app.websocket.hub import hub

router = APIRouter(prefix="/software", tags=["Software"])


class SoftwareActionRequest(BaseModel):
    action: str = Field(pattern=r"^(install|update|uninstall)$")
    package_id: str = Field(min_length=2, max_length=128, pattern=r"^[a-zA-Z0-9._-]+$")
    package_name: str = Field(default="", max_length=200)


@router.get("/{device_id}")
def get_software_inventory(
    device_id: int,
    search: Optional[str] = Query(default=None),
    _current: CurrentAdmin = Depends(require_permission("software:read")),
    db: Session = Depends(get_db),
):
    q = db.query(SoftwareInventoryItem).filter(SoftwareInventoryItem.device_id == device_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (SoftwareInventoryItem.name.ilike(like))
            | (SoftwareInventoryItem.publisher.ilike(like))
        )
    items = q.order_by(SoftwareInventoryItem.name.asc()).all()
    return [
        {
            "id": i.id,
            "name": i.name,
            "version": i.version,
            "publisher": i.publisher,
            "install_date": i.install_date,
            "is_outdated": i.is_outdated,
            "latest_version": i.latest_version,
            "updated_at": i.updated_at,
        }
        for i in items
    ]


@router.post("/{device_id}/refresh")
async def refresh_software_inventory(
    device_id: int,
    _current: CurrentAdmin = Depends(require_permission("software:read")),
    db: Session = Depends(get_db),
):
    try:
        res = await hub.send_command(device_id, "software_inventory", {}, timeout=30.0)
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Target device is offline")
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Device timed out")

    items = res.get("software", [])
    db.query(SoftwareInventoryItem).filter(SoftwareInventoryItem.device_id == device_id).delete()
    for item in items[:2000]:
        db.add(
            SoftwareInventoryItem(
                device_id=device_id,
                name=str(item.get("name", ""))[:200],
                version=str(item.get("version", ""))[:80],
                publisher=str(item.get("publisher", ""))[:160],
                install_date=str(item.get("install_date", ""))[:32],
            )
        )
    db.commit()
    return {"count": len(items)}


@router.post("/{device_id}/action")
async def execute_software_action(
    device_id: int,
    payload: SoftwareActionRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("software:manage")),
    db: Session = Depends(get_db),
):
    op = SoftwareOperation(
        device_id=device_id,
        admin_id=current.id,
        action=payload.action,
        package_id=payload.package_id,
        package_name=payload.package_name or payload.package_id,
        status="running",
    )
    db.add(op)
    db.commit()
    db.refresh(op)

    try:
        res = await hub.send_command(
            device_id,
            "software_action",
            {"action": payload.action, "package_id": payload.package_id},
            timeout=120.0,
        )
        op.status = "completed" if res.get("ok") else "failed"
        op.output_summary = (res.get("stdout") or res.get("stderr") or res.get("error") or "")[:2000]
        op.completed_at = datetime.now(timezone.utc)
        record_audit(
            db,
            action_type=f"software_{payload.action}",
            result="success" if res.get("ok") else "failed",
            admin_id=current.id,
            admin_username=current.username,
            device_id=device_id,
            ip_address=request.client.host if request.client else "",
            metadata={"package_id": payload.package_id},
        )
        create_notification(
            db,
            title=f"Software {payload.action.title()} {op.status.title()}",
            message=f"{payload.package_id} on device #{device_id}: {op.status}",
            severity="success" if op.status == "completed" else "error",
            device_id=device_id,
        )
        db.commit()
        return {"operation_id": op.id, "status": op.status, "output": op.output_summary}
    except Exception as exc:
        op.status = "failed"
        op.output_summary = str(exc)
        op.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/{device_id}/operations")
def list_software_operations(
    device_id: int,
    _current: CurrentAdmin = Depends(require_permission("software:read")),
    db: Session = Depends(get_db),
):
    ops = (
        db.query(SoftwareOperation)
        .filter(SoftwareOperation.device_id == device_id)
        .order_by(SoftwareOperation.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": o.id,
            "action": o.action,
            "package_id": o.package_id,
            "package_name": o.package_name,
            "status": o.status,
            "output_summary": o.output_summary,
            "created_at": o.created_at,
            "completed_at": o.completed_at,
        }
        for o in ops
    ]
