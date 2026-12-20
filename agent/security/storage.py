"""Secure credential and configuration storage for NEXUS Device Agent."""

import base64
import ctypes
import ctypes.wintypes
import json
import os
import platform
from pathlib import Path
from typing import Any, Dict, Optional


def default_agent_dir() -> Path:
    if platform.system() == "Windows":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path.home() / ".config"
    return base / "NexusAdminAgent"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_protect(data: bytes) -> bytes:
    if platform.system() != "Windows":
        return base64.b64encode(data)
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = _DATA_BLOB(len(data), ctypes.create_string_buffer(data, len(data)))
    blob_out = _DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), "NexusAgentToken", None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    if platform.system() != "Windows":
        return base64.b64decode(data)
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = _DATA_BLOB(len(data), ctypes.create_string_buffer(data, len(data)))
    blob_out = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


class AgentStorage:
    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = base_dir or default_agent_dir()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.base_dir / "config.json"
        self.secret_path = self.base_dir / "device_secret.dat"

    def load_config(self) -> Dict[str, Any]:
        if not self.config_path.exists():
            return {}
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def save_config(self, cfg: Dict[str, Any]) -> None:
        self.config_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

    def save_token(self, token: str) -> None:
        protected = _dpapi_protect(token.encode("utf-8"))
        self.secret_path.write_bytes(protected)

    def load_token(self) -> Optional[str]:
        if not self.secret_path.exists():
            return None
        raw = self.secret_path.read_bytes()
        return _dpapi_unprotect(raw).decode("utf-8")

    def clear_all(self) -> None:
        if self.config_path.exists():
            self.config_path.unlink()
        if self.secret_path.exists():
            self.secret_path.unlink()
