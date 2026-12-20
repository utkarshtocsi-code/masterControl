"""Pydantic schemas for Device Management & Enrollment."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DeviceEnrollRequest(BaseModel):
    device_uid: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    hostname: str = Field(min_length=1, max_length=120)
    os_name: str = Field(default="Windows", max_length=80)
    os_version: str = Field(default="", max_length=120)
    cpu_model: str = Field(default="", max_length=160)
    cpu_cores: int = Field(default=0, ge=0)
    ram_total_bytes: int = Field(default=0, ge=0)
    storage_total_bytes: int = Field(default=0, ge=0)
    storage_available_bytes: int = Field(default=0, ge=0)
    network_info: Dict[str, Any] = Field(default_factory=dict)
    agent_version: str = Field(default="1.0.0", max_length=32)
    enrollment_code: Optional[str] = Field(default=None, max_length=128)


class DeviceEnrollResponse(BaseModel):
    device_id: int
    device_uid: str
    registration_status: str
    claim_secret: str


class DeviceClaimRequest(BaseModel):
    claim_secret: str


class DeviceClaimResponse(BaseModel):
    device_id: int
    device_uid: str
    registration_status: str
    device_token: Optional[str] = None


class DeviceUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    auto_remote_enabled: Optional[bool] = None


class DeviceMetricSummary(BaseModel):
    cpu_percent: float
    ram_used_bytes: int
    ram_percent: float
    storage_used_bytes: int
    storage_percent: float
    net_sent_bps: float
    net_recv_bps: float
    uptime_seconds: int
    recorded_at: datetime


class DeviceResponse(BaseModel):
    id: int
    device_uid: str
    name: str
    description: str
    hostname: str
    os_name: str
    os_version: str
    cpu_model: str
    cpu_cores: int
    ram_total_bytes: int
    storage_total_bytes: int
    storage_available_bytes: int
    network_info: Dict[str, Any]
    agent_version: str
    status: str
    registration_status: str
    requires_attention: bool
    attention_reason: str
    auto_remote_enabled: bool = False
    last_seen_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    groups: List[str] = Field(default_factory=list)
    latest_metric: Optional[DeviceMetricSummary] = None
