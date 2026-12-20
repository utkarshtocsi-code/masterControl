"""Authorized command handler with strict path-jailing and input validation."""

import base64
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

import psutil

from monitoring.collector import collect_installed_software, collect_processes

_PKG_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{2,128}$")


def _resolve_safe_path(requested_path: str, allowed_roots: List[str]) -> Path:
    if not allowed_roots:
        raise PermissionError("No allowed file roots configured on this agent")
    target = Path(requested_path).resolve()
    for root_str in allowed_roots:
        root = Path(root_str).resolve()
        try:
            target.relative_to(root)
            return target
        except ValueError:
            continue
    raise PermissionError(f"Access denied: path '{requested_path}' is outside permitted directories")


def handle_command(action: str, params: Dict[str, Any], allowed_roots: List[str]) -> Dict[str, Any]:
    if action == "ping":
        return {"ok": True, "pong": True}

    if action == "get_processes":
        limit = min(int(params.get("limit", 150)), 500)
        return {"ok": True, "processes": collect_processes(limit=limit)}

    if action == "terminate_process":
        pid = int(params["pid"])
        if pid <= 4:
            raise PermissionError("Cannot terminate critical system process")
        proc = psutil.Process(pid)
        proc_name = proc.name()
        proc.terminate()
        return {"ok": True, "pid": pid, "name": proc_name, "status": "terminated"}

    if action == "file_roots":
        existing = [str(Path(r).resolve()) for r in allowed_roots if Path(r).exists()]
        return {"ok": True, "roots": existing}

    if action == "file_list":
        path_str = params.get("path") or (allowed_roots[0] if allowed_roots else "")
        target = _resolve_safe_path(path_str, allowed_roots)
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {target}")
        entries = []
        for entry in sorted(target.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower())):
            try:
                st = entry.stat()
                entries.append(
                    {
                        "name": entry.name,
                        "path": str(entry),
                        "is_dir": entry.is_dir(),
                        "size": 0 if entry.is_dir() else int(st.st_size),
                        "modified_at": st.st_mtime,
                    }
                )
            except OSError:
                continue
        return {"ok": True, "path": str(target), "entries": entries}

    if action == "file_mkdir":
        target = _resolve_safe_path(params["path"], allowed_roots)
        target.mkdir(parents=False, exist_ok=False)
        return {"ok": True, "path": str(target)}

    if action == "file_rename":
        src = _resolve_safe_path(params["path"], allowed_roots)
        new_name = Path(params["new_name"]).name
        if not new_name or new_name in (".", ".."):
            raise ValueError("Invalid target name")
        dst = _resolve_safe_path(str(src.parent / new_name), allowed_roots)
        src.rename(dst)
        return {"ok": True, "path": str(dst)}

    if action == "file_delete":
        target = _resolve_safe_path(params["path"], allowed_roots)
        for r in allowed_roots:
            if target == Path(r).resolve():
                raise PermissionError("Cannot delete a configured root directory")
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"ok": True, "deleted": str(target)}

    if action == "file_read":
        target = _resolve_safe_path(params["path"], allowed_roots)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {target}")
        max_bytes = min(int(params.get("max_bytes", 10 * 1024 * 1024)), 25 * 1024 * 1024)
        size = target.stat().st_size
        if size > max_bytes:
            raise ValueError(f"File exceeds transfer limit ({size} > {max_bytes} bytes)")
        data = base64.b64encode(target.read_bytes()).decode("ascii")
        return {"ok": True, "name": target.name, "size": size, "content_b64": data}

    if action == "file_write":
        target = _resolve_safe_path(params["path"], allowed_roots)
        raw = base64.b64decode(params["content_b64"])
        target.write_bytes(raw)
        return {"ok": True, "path": str(target), "size": len(raw)}

    if action == "software_inventory":
        return {"ok": True, "software": collect_installed_software()}

    if action == "software_action":
        op = params.get("action")
        pkg_id = str(params.get("package_id", ""))
        if op not in ("install", "update", "uninstall") or not _PKG_ID_RE.match(pkg_id):
            raise ValueError("Invalid software operation or package_id")
        if platform.system() != "Windows":
            raise NotImplementedError("winget operations are only supported on Windows")
        winget_cmd = {
            "install": ["winget", "install", "--id", pkg_id, "--exact", "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            "update": ["winget", "upgrade", "--id", pkg_id, "--exact", "--silent", "--accept-package-agreements", "--accept-source-agreements"],
            "uninstall": ["winget", "uninstall", "--id", pkg_id, "--exact", "--silent"],
        }[op]
        proc = subprocess.run(winget_cmd, capture_output=True, text=True, timeout=300)
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-2000:],
            "stderr": proc.stderr[-1000:],
        }

    if action == "power_action":
        op = params.get("action")
        delay = max(5, min(int(params.get("delay_seconds", 15)), 3600))
        if op not in ("restart", "shutdown"):
            raise ValueError("Unsupported power action")
        if platform.system() == "Windows":
            flag = "/r" if op == "restart" else "/s"
            subprocess.run(
                ["shutdown", flag, "/t", str(delay), "/c", f"NEXUS ADMIN: Authorized {op} initiated by administrator."],
                check=True,
            )
            return {"ok": True, "action": op, "delay_seconds": delay}
        raise NotImplementedError("Power management currently targets Windows")

    if action == "session_banner":
        admin_user = str(params.get("admin_username", "Administrator"))
        state = str(params.get("state", "started"))
        print(f"[NEXUS AGENT NOTICE] Remote desktop session {state} by {admin_user}", flush=True)
        return {"ok": True, "notified": True}

    raise ValueError(f"Unknown command action: {action}")
