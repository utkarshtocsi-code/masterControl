"""Authentication, MFA, and administrator account endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.entities import AdminSession, Administrator, Role
from app.schemas.auth import (
    AdminProfileResponse,
    CreateAdminRequest,
    InitialSetupRequest,
    LoginRequest,
    MfaDisableRequest,
    MfaEnrollResponse,
    MfaVerifyRequest,
    RefreshRequest,
    SetupStatusResponse,
    TokenResponse,
)
from app.security.crypto import (
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    generate_secure_token,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    hash_token,
    verify_password,
    verify_totp_code,
)
from app.security.deps import CurrentAdmin, get_current_admin, require_permission
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _build_profile(admin: Administrator) -> AdminProfileResponse:
    perms = [rp.permission.code for rp in admin.role.permissions] if admin.role else []
    return AdminProfileResponse(
        id=admin.id,
        username=admin.username,
        email=admin.email,
        full_name=admin.full_name,
        role=admin.role.name if admin.role else "viewer",
        permissions=perms,
        mfa_enabled=admin.mfa_enabled,
        is_active=admin.is_active,
        last_login_at=admin.last_login_at,
        created_at=admin.created_at,
    )


@router.get("/setup-status", response_model=SetupStatusResponse)
def get_setup_status(db: Session = Depends(get_db)):
    count = db.query(Administrator).count()
    return SetupStatusResponse(needs_setup=(count == 0))


@router.post("/setup", response_model=AdminProfileResponse, status_code=status.HTTP_201_CREATED)
def initial_setup(payload: InitialSetupRequest, request: Request, db: Session = Depends(get_db)):
    if db.query(Administrator).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial setup has already been completed",
        )
    role = db.query(Role).filter(Role.name == "super_admin").first()
    if not role:
        raise HTTPException(status_code=500, detail="RBAC roles not initialized")

    admin = Administrator(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name or payload.username,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(admin)
    db.flush()
    record_audit(
        db,
        action_type="initial_admin_created",
        admin_id=admin.id,
        admin_username=admin.username,
        ip_address=_client_ip(request),
        metadata={"role": "super_admin"},
    )
    db.commit()
    db.refresh(admin)
    return _build_profile(admin)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = _client_ip(request)
    admin = db.query(Administrator).filter(Administrator.username == payload.username).first()

    if not admin:
        record_audit(
            db,
            action_type="admin_login",
            result="failed",
            admin_username=payload.username,
            ip_address=ip,
            metadata={"reason": "unknown_username"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    now = datetime.now(timezone.utc)
    if admin.locked_until:
        locked_until = admin.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed login attempts",
            )

    if not admin.is_active or not verify_password(payload.password, admin.password_hash):
        admin.failed_login_attempts += 1
        if admin.failed_login_attempts >= settings.login_max_attempts:
            admin.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
        record_audit(
            db,
            action_type="admin_login",
            result="failed",
            admin_id=admin.id,
            admin_username=admin.username,
            ip_address=ip,
            metadata={"attempts": admin.failed_login_attempts},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if admin.mfa_enabled:
        if not payload.totp_code:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="MFA_REQUIRED",
            )
        secret = decrypt_secret(admin.totp_secret_encrypted or "")
        if not verify_totp_code(secret, payload.totp_code):
            record_audit(
                db,
                action_type="admin_login",
                result="failed",
                admin_id=admin.id,
                admin_username=admin.username,
                ip_address=ip,
                metadata={"reason": "invalid_totp"},
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code")

    admin.failed_login_attempts = 0
    admin.locked_until = None
    admin.last_login_at = now

    perms = [rp.permission.code for rp in admin.role.permissions] if admin.role else []
    role_name = admin.role.name if admin.role else "viewer"
    access_token = create_access_token(str(admin.id), role_name, perms)

    raw_refresh = generate_secure_token(40)
    session = AdminSession(
        admin_id=admin.id,
        refresh_token_hash=hash_token(raw_refresh),
        ip_address=ip,
        user_agent=request.headers.get("user-agent", "")[:255],
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    record_audit(
        db,
        action_type="admin_login",
        result="success",
        admin_id=admin.id,
        admin_username=admin.username,
        ip_address=ip,
    )
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    now = datetime.now(timezone.utc)
    rhash = hash_token(payload.refresh_token)
    session = (
        db.query(AdminSession)
        .filter(AdminSession.refresh_token_hash == rhash, AdminSession.revoked_at.is_(None))
        .first()
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    exp = session.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    admin = session.administrator
    if not admin or not admin.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive")

    # Rotate refresh token
    session.revoked_at = now
    new_refresh = generate_secure_token(40)
    new_session = AdminSession(
        admin_id=admin.id,
        refresh_token_hash=hash_token(new_refresh),
        ip_address=session.ip_address,
        user_agent=session.user_agent,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(new_session)

    perms = [rp.permission.code for rp in admin.role.permissions] if admin.role else []
    role_name = admin.role.name if admin.role else "viewer"
    access_token = create_access_token(str(admin.id), role_name, perms)
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/logout")
def logout(
    payload: RefreshRequest,
    request: Request,
    current: CurrentAdmin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rhash = hash_token(payload.refresh_token)
    session = (
        db.query(AdminSession)
        .filter(AdminSession.refresh_token_hash == rhash, AdminSession.admin_id == current.id)
        .first()
    )
    if session and not session.revoked_at:
        session.revoked_at = datetime.now(timezone.utc)
    record_audit(
        db,
        action_type="admin_logout",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=AdminProfileResponse)
def get_me(current: CurrentAdmin = Depends(get_current_admin)):
    return _build_profile(current.admin)


@router.post("/mfa/enroll", response_model=MfaEnrollResponse)
def enroll_mfa(
    current: CurrentAdmin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    secret = generate_totp_secret()
    current.admin.totp_secret_encrypted = encrypt_secret(secret)
    current.admin.mfa_enabled = False
    db.commit()
    return MfaEnrollResponse(
        secret=secret,
        provisioning_uri=get_totp_uri(secret, current.username),
    )


@router.post("/mfa/verify")
def verify_mfa(
    payload: MfaVerifyRequest,
    request: Request,
    current: CurrentAdmin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if not current.admin.totp_secret_encrypted:
        raise HTTPException(status_code=400, detail="MFA enrollment not started")
    secret = decrypt_secret(current.admin.totp_secret_encrypted)
    if not verify_totp_code(secret, payload.code):
        raise HTTPException(status_code=400, detail="Invalid verification code")
    current.admin.mfa_enabled = True
    record_audit(
        db,
        action_type="mfa_enabled",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
def disable_mfa(
    payload: MfaDisableRequest,
    request: Request,
    current: CurrentAdmin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.password, current.admin.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    if current.admin.mfa_enabled:
        secret = decrypt_secret(current.admin.totp_secret_encrypted or "")
        if not verify_totp_code(secret, payload.code):
            raise HTTPException(status_code=400, detail="Invalid MFA code")
    current.admin.mfa_enabled = False
    current.admin.totp_secret_encrypted = None
    record_audit(
        db,
        action_type="mfa_disabled",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"mfa_enabled": False}


@router.get("/admins", response_model=List[AdminProfileResponse])
def list_admins(
    _current: CurrentAdmin = Depends(require_permission("security:manage")),
    db: Session = Depends(get_db),
):
    admins = db.query(Administrator).order_by(Administrator.id.asc()).all()
    return [_build_profile(a) for a in admins]


@router.post("/admins", response_model=AdminProfileResponse, status_code=status.HTTP_201_CREATED)
def create_admin(
    payload: CreateAdminRequest,
    request: Request,
    current: CurrentAdmin = Depends(require_permission("security:manage")),
    db: Session = Depends(get_db),
):
    if db.query(Administrator).filter(
        (Administrator.username == payload.username) | (Administrator.email == payload.email)
    ).first():
        raise HTTPException(status_code=409, detail="Username or email already exists")

    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=400, detail=f"Unknown role: {payload.role_name}")

    new_admin = Administrator(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name or payload.username,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(new_admin)
    db.flush()
    record_audit(
        db,
        action_type="admin_created",
        admin_id=current.id,
        admin_username=current.username,
        ip_address=_client_ip(request),
        metadata={"created_username": new_admin.username, "role": role.name},
    )
    db.commit()
    db.refresh(new_admin)
    return _build_profile(new_admin)
