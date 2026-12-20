"""Authorized remote file management endpoints."""

import base64
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import FileTransfer
from app.security.deps import CurrentAdmin, require_permission
from app.services.audit_service import record_audit
from app.websocket.hub import hub

router = APIRouter(prefix="/files", tags=["File Manager"])


class MkdirRequest(BaseModel):
    path: str


class RenameRequest(BaseModel):
    path: str
    new_name: str


class DeleteFileRequest(BaseModel):
    path: str


async def _exec_agent_cmd(device_id: int, action: str, params: dict):
    try:
        res = await hub.send_command(device_id, action, params, timeout=20.0)
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Target device is offline")
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Device timed out")
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Operation failed"))
    return res


@router.get("/{device_id}/roots")
async def get_allowed_roots(
    device_id: int,
    _current: CurrentAdmin = Depends(require_permission("files:read")),
):
    return await _exec_agent_cmd(device_id, "file_roots", {})


@router.get("/{device_id}/list")
async def list_directory(
    device_id: int,
    path: Optional[str] = Query(default=None),
    _current: CurrentAdmin = Depends(require_permission("files:read")),
):
    return await _exec_agent_cmd(device_id, "file_list", {"path": path})


@router.post("/{device_id}/mkdir")
async def create_directory(
    device_id: int,
    payload: MkdirRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("files:write")),
    db: Session = Depends(get_db),
):
    res = await _exec_agent_cmd(device_id, "file_mkdir", {"path": payload.path})
    record_audit(
        db,
        action_type="file_mkdir",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device_id,
        ip_address=request.client.host if request.client else "",
        metadata={"path": payload.path},
    )
    db.commit()
    return res


@router.post("/{device_id}/rename")
async def rename_path(
    device_id: int,
    payload: RenameRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("files:write")),
    db: Session = Depends(get_db),
):
    res = await _exec_agent_cmd(
        device_id, "file_rename", {"path": payload.path, "new_name": payload.new_name}
    )
    record_audit(
        db,
        action_type="file_rename",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device_id,
        ip_address=request.client.host if request.client else "",
        metadata={"path": payload.path, "new_name": payload.new_name},
    )
    db.commit()
    return res


@router.post("/{device_id}/delete")
async def delete_path(
    device_id: int,
    payload: DeleteFileRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("files:write")),
    db: Session = Depends(get_db),
):
    res = await _exec_agent_cmd(device_id, "file_delete", {"path": payload.path})
    record_audit(
        db,
        action_type="file_delete",
        admin_id=current.id,
        admin_username=current.username,
        device_id=device_id,
        ip_address=request.client.host if request.client else "",
        metadata={"path": payload.path},
    )
    db.commit()
    return res


@router.get("/{device_id}/download")
async def download_file(
    device_id: int,
    path: str = Query(...),
    request: Request = None,
    current: CurrentAdmin = Depends(require_permission("files:read")),
    db: Session = Depends(get_db),
):
    transfer = FileTransfer(
        transfer_uid=str(uuid.uuid4()),
        device_id=device_id,
        admin_id=current.id,
        direction="download",
        remote_path=path,
        status="in_progress",
    )
    db.add(transfer)
    db.commit()

    try:
        res = await _exec_agent_cmd(device_id, "file_read", {"path": path})
        raw = base64.b64decode(res["content_b64"])
        transfer.file_size = len(raw)
        transfer.bytes_transferred = len(raw)
        transfer.status = "completed"
        transfer.completed_at = datetime.now(timezone.utc)
        record_audit(
            db,
            action_type="file_download",
            admin_id=current.id,
            admin_username=current.username,
            device_id=device_id,
            ip_address=request.client.host if request and request.client else "",
            metadata={"path": path, "size": len(raw)},
        )
        db.commit()
        return Response(
            content=raw,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{res["name"]}"'},
        )
    except Exception as exc:
        transfer.status = "failed"
        transfer.error_message = str(exc)[:250]
        db.commit()
        raise


@router.post("/{device_id}/upload")
async def upload_file(
    device_id: int,
    remote_path: str = Form(...),
    file: UploadFile = File(...),
    request: Request = None,
    current: CurrentAdmin = Depends(require_permission("files:write")),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 20 MB upload limit")

    transfer = FileTransfer(
        transfer_uid=str(uuid.uuid4()),
        device_id=device_id,
        admin_id=current.id,
        direction="upload",
        remote_path=remote_path,
        file_size=len(raw),
        status="in_progress",
    )
    db.add(transfer)
    db.commit()

    try:
        b64 = base64.b64encode(raw).decode("ascii")
        res = await _exec_agent_cmd(
            device_id, "file_write", {"path": remote_path, "content_b64": b64}
        )
        transfer.bytes_transferred = len(raw)
        transfer.status = "completed"
        transfer.completed_at = datetime.now(timezone.utc)
        record_audit(
            db,
            action_type="file_upload",
            admin_id=current.id,
            admin_username=current.username,
            device_id=device_id,
            ip_address=request.client.host if request and request.client else "",
            metadata={"path": remote_path, "size": len(raw)},
        )
        db.commit()
        return res
    except Exception as exc:
        transfer.status = "failed"
        transfer.error_message = str(exc)[:250]
        db.commit()
        raise


@router.get("/transfers/history")
def list_transfers(
    device_id: Optional[int] = Query(default=None),
    _current: CurrentAdmin = Depends(require_permission("files:read")),
    db: Session = Depends(get_db),
):
    q = db.query(FileTransfer).order_by(FileTransfer.created_at.desc())
    if device_id is not None:
        q = q.filter(FileTransfer.device_id == device_id)
    rows = q.limit(100).all()
    return [
        {
            "id": r.id,
            "transfer_uid": r.transfer_uid,
            "device_id": r.device_id,
            "direction": r.direction,
            "remote_path": r.remote_path,
            "file_size": r.file_size,
            "bytes_transferred": r.bytes_transferred,
            "status": r.status,
            "error_message": r.error_message,
            "created_at": r.created_at,
        }
        for r in rows
    ]
