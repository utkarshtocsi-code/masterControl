"""Pydantic schemas for authentication, MFA, and admin management."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class SetupStatusResponse(BaseModel):
    needs_setup: bool


class InitialSetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    full_name: str = Field(default="", max_length=120)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    totp_code: Optional[str] = Field(default=None, max_length=12)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    mfa_required: bool = False


class RefreshRequest(BaseModel):
    refresh_token: str


class AdminProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    permissions: List[str]
    mfa_enabled: bool
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class MfaEnrollResponse(BaseModel):
    secret: str
    provisioning_uri: str


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class MfaDisableRequest(BaseModel):
    password: str
    code: str = Field(min_length=6, max_length=12)


class CreateAdminRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    full_name: str = Field(default="", max_length=120)
    password: str = Field(min_length=10, max_length=128)
    role_name: str = Field(default="operator")
