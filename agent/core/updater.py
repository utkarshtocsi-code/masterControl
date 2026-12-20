"""SHA-256 verified self-updater via GitHub Releases for NEXUS binaries."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Tuple

import httpx

APP_VERSION = "1.4.0"
GITHUB_REPO = os.environ.get("NEXUS_GITHUB_REPO", "utkarshtocsi-code/masterControl")


def _parse_version(tag: str) -> Tuple[int, ...]:
    cleaned = tag.strip().lstrip("vV").split("-")[0]
    parts = []
    for p in cleaned.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def cleanup_old_binary() -> None:
    if not getattr(sys, "frozen", False):
        return
    old_path = Path(f"{sys.executable}.old")
    if old_path.exists():
        try:
            old_path.unlink()
        except OSError:
            pass


def check_for_update(asset_name: str, current_version: str = APP_VERSION) -> Optional[Tuple[str, str, Optional[str]]]:
    """Return (latest_version, asset_url, checksums_url) if an update is available, else None."""
    api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        resp = client.get(api_url, headers={"Accept": "application/vnd.github+json"})
        if resp.status_code == 404:
            raise RuntimeError("Release not found (if GitHub repo is Private, make it Public)")
        if resp.status_code != 200:
            raise RuntimeError(f"GitHub API HTTP {resp.status_code}")
        data = resp.json()

    latest_tag = str(data.get("tag_name", ""))
    if not latest_tag or _parse_version(latest_tag) <= _parse_version(current_version):
        return None

    asset_url = None
    checksums_url = None
    for asset in data.get("assets", []):
        name = asset.get("name", "")
        if name == asset_name:
            asset_url = asset.get("browser_download_url")
        elif name == "checksums.txt":
            checksums_url = asset.get("browser_download_url")

    if not asset_url:
        return None
    return (latest_tag.lstrip("vV"), asset_url, checksums_url)


def _verify_sha256(file_path: Path, asset_name: str, checksums_url: Optional[str]) -> bool:
    if not checksums_url:
        return True
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        resp = client.get(checksums_url)
        if resp.status_code != 200:
            return False
        text = resp.text

    expected_hash = None
    for line in text.splitlines():
        if asset_name.lower() in line.lower():
            for token in line.replace("|", " ").split():
                if len(token) == 64 and all(c in "0123456789abcdefABCDEF" for c in token):
                    expected_hash = token.lower()
                    break
    if not expected_hash:
        return True

    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower() == expected_hash


def download_and_apply_update(
    asset_name: str,
    asset_url: str,
    checksums_url: Optional[str],
    relaunch_args: Optional[list[str]] = None,
) -> bool:
    """Download, verify SHA-256, swap running frozen .exe, and relaunch."""
    if not getattr(sys, "frozen", False):
        return False

    tmp_dir = Path(tempfile.mkdtemp(prefix="nexus_upd_"))
    tmp_file = tmp_dir / asset_name
    try:
        with httpx.Client(timeout=120.0, follow_redirects=True) as client:
            with client.stream("GET", asset_url) as r:
                r.raise_for_status()
                with tmp_file.open("wb") as f:
                    for chunk in r.iter_bytes(65536):
                        f.write(chunk)

        if not _verify_sha256(tmp_file, asset_name, checksums_url):
            raise ValueError("SHA-256 checksum verification failed")

        exe_path = Path(sys.executable)
        old_path = Path(f"{sys.executable}.old")
        if old_path.exists():
            old_path.unlink()

        exe_path.rename(old_path)
        shutil.move(str(tmp_file), str(exe_path))

        cmd = [str(exe_path), *(relaunch_args or [])]
        subprocess.Popen(cmd, close_fds=True)
        return True
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
