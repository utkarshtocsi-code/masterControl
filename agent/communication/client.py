"""Enrollment and WebSocket communication client for NEXUS Device Agent."""

import asyncio
import json
import os
import socket
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import httpx
import websockets

from core.commands import handle_command
from core.remote_desktop import RemoteDesktopController
from monitoring.collector import collect_installed_software, collect_metrics, get_system_profile
from security.storage import AgentStorage


def enroll_and_wait(
    storage: AgentStorage,
    server_url: str,
    device_name: str,
    allowed_paths: List[str],
    enrollment_code: str = "",
    verify_tls: bool = True,
    poll_interval: float = 3.0,
    timeout_seconds: float = 300.0,
    status_callback: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    def _notify(msg: str) -> None:
        print(f"[NEXUS AGENT] {msg}", flush=True)
        if status_callback:
            status_callback(msg)

    server_url = server_url.rstrip("/")
    profile = get_system_profile()
    cfg = storage.load_config()

    payload = {
        "device_uid": cfg.get("device_uid"),
        "name": device_name or profile["hostname"],
        "enrollment_code": enrollment_code or None,
        **profile,
    }

    with httpx.Client(verify=verify_tls, timeout=15.0) as client:
        resp = client.post(f"{server_url}/api/v1/devices/enroll", json=payload)
        resp.raise_for_status()
        enroll_data = resp.json()

    device_uid = enroll_data["device_uid"]
    claim_secret = enroll_data["claim_secret"]

    cfg.update(
        {
            "server_url": server_url,
            "device_uid": device_uid,
            "device_name": payload["name"],
            "allowed_paths": allowed_paths,
            "verify_tls": verify_tls,
        }
    )
    storage.save_config(cfg)
    _notify(f"Enrollment requested for '{payload['name']}' (UID: {device_uid}). Waiting for Admin approval...")

    deadline = time.monotonic() + timeout_seconds
    with httpx.Client(verify=verify_tls, timeout=15.0) as client:
        while time.monotonic() < deadline:
            r = client.post(
                f"{server_url}/api/v1/devices/enroll/{device_uid}/claim",
                json={"claim_secret": claim_secret},
            )
            r.raise_for_status()
            data = r.json()
            status = data["registration_status"]
            if status == "approved" and data.get("device_token"):
                storage.save_token(data["device_token"])
                print("[NEXUS AGENT] Device approved! Credentials stored securely.", flush=True)
                return cfg
            if status in ("rejected", "revoked"):
                raise RuntimeError(f"Enrollment {status} by administrator")
            time.sleep(poll_interval)

    raise TimeoutError("Timed out waiting for administrator approval")


async def run_agent_loop(
    storage: AgentStorage,
    metrics_interval: float = 5.0,
    on_status: Optional[Callable[[str], None]] = None,
    stop_event: Optional[threading.Event] = None,
) -> None:
    cfg = storage.load_config()
    token = storage.load_token()
    if not cfg.get("server_url") or not token:
        raise RuntimeError("Agent is not enrolled. Run 'enroll' first.")

    server_url: str = cfg["server_url"].rstrip("/")
    ws_url = server_url.replace("https://", "wss://").replace("http://", "ws://") + "/ws/agent"
    allowed_paths: List[str] = cfg.get("allowed_paths") or [os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"))]

    backoff = 2.0
    use_ipv4 = True
    while not (stop_event and stop_event.is_set()):
        try:
            if on_status:
                on_status("Connecting...")
            async with websockets.connect(
                ws_url,
                additional_headers={"Authorization": f"Bearer {token}"},
                family=socket.AF_INET if use_ipv4 else socket.AF_UNSPEC,
                open_timeout=45,
                ping_interval=20,
                ping_timeout=20,
            ) as ws:
                backoff = 2.0
                if on_status:
                    on_status("Connected")
                print(f"[NEXUS AGENT] Connected to {server_url} as {cfg.get('device_uid')}", flush=True)

                # Push initial software inventory once on connect
                try:
                    sw = await asyncio.to_thread(collect_installed_software)
                    await ws.send(json.dumps({"type": "software_inventory", "data": sw}))
                except Exception as exc:
                    print(f"[NEXUS AGENT] Software inventory warning: {exc}", flush=True)

                remote_ctrl = RemoteDesktopController()

                async def metrics_sender():
                    while True:
                        m = await asyncio.to_thread(collect_metrics)
                        await ws.send(json.dumps({"type": "metrics", "data": m}))
                        await asyncio.sleep(metrics_interval)

                async def screen_sender():
                    target_interval = 1.0 / 14.0
                    while True:
                        if remote_ctrl.active:
                            t0 = time.monotonic()
                            try:
                                jpeg_bytes = await asyncio.to_thread(remote_ctrl.capture_jpeg_bytes)
                                if jpeg_bytes is not None:
                                    await ws.send(jpeg_bytes)
                            except Exception as exc:
                                print(f"[NEXUS AGENT] Screen send warning: {exc}", flush=True)
                            elapsed = time.monotonic() - t0
                            await asyncio.sleep(max(0.01, target_interval - elapsed))
                        else:
                            await asyncio.sleep(0.2)

                sender_task = asyncio.create_task(metrics_sender())
                screen_task = asyncio.create_task(screen_sender())
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        mtype = msg.get("type")
                        if mtype == "command":
                            req_id = msg["request_id"]
                            action = msg["action"]
                            params = msg.get("params", {})
                            try:
                                result = await asyncio.to_thread(
                                    handle_command, action, params, allowed_paths
                                )
                            except Exception as exc:
                                result = {"ok": False, "error": str(exc)}
                            await ws.send(
                                json.dumps(
                                    {
                                        "type": "command_result",
                                        "request_id": req_id,
                                        "result": result,
                                    }
                                )
                            )
                        elif mtype == "remote_start":
                            remote_ctrl.start(
                                str(msg.get("session_uid", "")),
                                str(msg.get("admin_username", "Administrator")),
                            )
                            if on_status:
                                on_status(f"Remote Session ({msg.get('admin_username', 'Admin')})")
                        elif mtype == "remote_stop":
                            remote_ctrl.stop()
                            if on_status:
                                on_status("Connected")
                        elif mtype == "remote_quality":
                            remote_ctrl.set_quality(
                                int(msg.get("max_width", 1920)),
                                int(msg.get("quality", 82)),
                            )
                        elif mtype == "remote_input":
                            await asyncio.to_thread(remote_ctrl.apply_input, msg.get("event", {}))
                finally:
                    remote_ctrl.stop()
                    sender_task.cancel()
                    screen_task.cancel()

        except websockets.InvalidStatus as exc:
            if on_status:
                on_status("Auth Rejected")
            print(f"[NEXUS AGENT] Connection rejected ({exc}). Check if credentials were revoked.", flush=True)
            await asyncio.sleep(backoff)
        except Exception as exc:
            use_ipv4 = not use_ipv4
            if on_status:
                on_status(f"Reconnecting ({backoff:.0f}s)")
            print(f"[NEXUS AGENT] Disconnected ({exc}). Reconnecting in {backoff:.0f}s...", flush=True)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60.0)
