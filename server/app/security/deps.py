"""FastAPI authentication and RBAC dependencies."""

from typing import Callable, List
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import Administrator, Device, DeviceCredential
from app.security.crypto import decode_access_token, hash_token

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentAdmin:
    def __init__(self, admin: Administrator, permissions: List[str]):
        self.admin = admin
        self.id = admin.id
        self.username = admin.username
        self.role = admin.role.name if admin.role else "viewer"
        self.permissions = permissions


def get_current_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentAdmin:
    if not creds or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    try:
        payload = decode_access_token(creds.credentials)
        admin_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )

    admin = db.query(Administrator).filter(Administrator.id == admin_id).first()
    if not admin or not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator account inactive or not found",
        )

    perms = [rp.permission.code for rp in admin.role.permissions] if admin.role else []
    return CurrentAdmin(admin=admin, permissions=perms)


def require_permission(permission_code: str) -> Callable[[CurrentAdmin], CurrentAdmin]:
    def _checker(current: CurrentAdmin = Depends(get_current_admin)) -> CurrentAdmin:
        if current.role == "super_admin" or permission_code in current.permissions:
            return current
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required permission: {permission_code}",
        )

    return _checker


def authenticate_device_token(token: str, db: Session) -> Device | None:
    if not token:
        return None
    thash = hash_token(token)
    cred = (
        db.query(DeviceCredential)
        .filter(DeviceCredential.token_hash == thash, DeviceCredential.is_revoked.is_(False))
        .first()
    )
    if not cred:
        return None
    device = db.query(Device).filter(Device.id == cred.device_id).first()
    if not device or device.registration_status != "approved":
        return None
    return device
