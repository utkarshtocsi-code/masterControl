"""Task Manager (process monitoring) and Power Management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.security.deps import CurrentAdmin, require_permission
from app.services.audit_service import create_notification, record_audit
from app.websocket.hub import hub

router = APIRouter(prefix="/control", tags=["Control"])


class TerminateProcessRequest(BaseModel):
    pid: int = Field(gt=4)


class PowerActionRequest(BaseModel):
    action: str = Field(pattern=r"^(restart|shutdown)$")
    delay_seconds: int = Field(default=15, ge=5, le=3600)


@router.get("/{device_id}/processes")
async def get_processes(
    device_id: int,
    _current: CurrentAdmin = Depends(require_permission("processes:read")),
):
    try:
        res = await hub.send_command(device_id, "get_processes", {"limit": 150}, timeout=15.0)
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Target device is offline")
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Device timed out")
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Failed to fetch processes"))
    return res["processes"]


@router.post("/{device_id}/processes/terminate")
async def terminate_process(
    device_id: int,
    payload: TerminateProcessRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("processes:manage")),
    db: Session = Depends(get_db),
):
    try:
        res = await hub.send_command(
            device_id, "terminate_process", {"pid": payload.pid}, timeout=10.0
        )
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Target device is offline")
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Device timed out")

    record_audit(
        db,
        action_type="process_terminated",
        result="success" if res.get("ok") else "failed",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device_id,
        ip_address=request.client.host if request.client else "",
        metadata={"pid": payload.pid, "name": res.get("name", "")},
    )
    db.commit()
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Failed to terminate process"))
    return res


@router.post("/{device_id}/power")
async def power_action(
    device_id: int,
    payload: PowerActionRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("power:manage")),
    db: Session = Depends(get_db),
):
    try:
        res = await hub.send_command(
            device_id,
            "power_action",
            {"action": payload.action, "delay_seconds": payload.delay_seconds},
            timeout=15.0,
        )
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Target device is offline")
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Device timed out")

    record_audit(
        db,
        action_type=f"power_{payload.action}",
        result="success" if res.get("ok") else "failed",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device_id,
        ip_address=request.client.host if request.client else "",
        metadata={"delay_seconds": payload.delay_seconds},
    )
    create_notification(
        db,
        title=f"Power {payload.action.title()} Scheduled",
        message=f"Administrator {current.username} initiated {payload.action} on device #{device_id} (delay {payload.delay_seconds}s).",
        severity="warning",
        device_id=device_id,
    )
    db.commit()
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Power action failed"))
    return res
