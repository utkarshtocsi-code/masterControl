"""Visible Windows System Tray runner for NEXUS Device Agent."""

import asyncio
import os
import subprocess
import threading
from pathlib import Path

from PIL import Image, ImageDraw
import pystray

from communication.client import run_agent_loop
from core.startup import disable_startup, enable_startup, is_startup_enabled
from core.updater import (
    APP_VERSION,
    check_for_update,
    cleanup_old_binary,
    download_and_apply_update,
)
from security.storage import AgentStorage


def _create_tray_icon_image(color: str = "#3b82f6") -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((6, 6, 58, 58), radius=14, fill="#0f172a", outline=color, width=4)
    draw.ellipse((22, 22, 42, 42), fill=color)
    return img


def run_tray_agent(storage: AgentStorage, metrics_interval: float = 5.0) -> None:
    cleanup_old_binary()
    cfg = storage.load_config()
    stop_event = threading.Event()
    status_state = {"text": "Starting..."}
    icon_ref: dict[str, pystray.Icon | None] = {"icon": None}

    def update_status(new_status: str) -> None:
        status_state["text"] = new_status
        ic = icon_ref.get("icon")
        if ic:
            ic.title = f"NEXUS Agent ({cfg.get('device_name', 'Device')}) — {new_status}"
            color = "#10b981" if new_status == "Connected" else "#f59e0b"
            ic.icon = _create_tray_icon_image(color)

    def agent_thread() -> None:
        try:
            asyncio.run(
                run_agent_loop(
                    storage=storage,
                    metrics_interval=metrics_interval,
                    on_status=update_status,
                    stop_event=stop_event,
                )
            )
        except Exception as exc:
            update_status(f"Stopped: {exc}")

    def toggle_startup(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        if is_startup_enabled():
            disable_startup()
        else:
            enable_startup()
        icon.update_menu()

    def open_allowed_folder(_icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        paths = cfg.get("allowed_paths") or []
        if paths and Path(paths[0]).exists():
            os.startfile(paths[0])  # type: ignore[attr-defined]

    def uninstall_agent(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        stop_event.set()
        disable_startup()
        storage.clear_all()
        icon.stop()

    def quit_agent(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        stop_event.set()
        icon.stop()

    def perform_update_check(manual: bool = False) -> None:
        try:
            res = check_for_update("NexusDeviceAgent.exe")
            if not res:
                if manual:
                    update_status(f"Up to date (v{APP_VERSION})")
                return
            ver, url, csum = res
            update_status(f"Updating to v{ver}...")
            applied = download_and_apply_update("NexusDeviceAgent.exe", url, csum, relaunch_args=["tray"])
            if applied:
                stop_event.set()
                ic = icon_ref.get("icon")
                if ic:
                    ic.stop()
        except Exception as exc:
            if manual:
                update_status(f"Update error: {exc}")

    def auto_update_loop() -> None:
        if stop_event.wait(15):
            return
        while not stop_event.is_set():
            perform_update_check(manual=False)
            if stop_event.wait(6 * 3600):
                break

    menu = pystray.Menu(
        pystray.MenuItem(lambda _i: f"Device: {cfg.get('device_name', 'Unknown')}", None, enabled=False),
        pystray.MenuItem(lambda _i: f"Status: {status_state['text']}", None, enabled=False),
        pystray.MenuItem(f"Version: v{APP_VERSION}", None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "Run on Windows Startup",
            toggle_startup,
            checked=lambda _i: is_startup_enabled(),
        ),
        pystray.MenuItem("Open Permitted Folder", open_allowed_folder),
        pystray.MenuItem("Check for Updates", lambda _i, _m: threading.Thread(target=perform_update_check, args=(True,), daemon=True).start()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Deregister & Uninstall Agent", uninstall_agent),
        pystray.MenuItem("Exit Tray", quit_agent),
    )

    icon = pystray.Icon(
        "nexus_device_agent",
        _create_tray_icon_image("#3b82f6"),
        f"NEXUS Agent ({cfg.get('device_name', 'Device')})",
        menu=menu,
    )
    icon_ref["icon"] = icon
    threading.Thread(target=agent_thread, daemon=True).start()
    threading.Thread(target=auto_update_loop, daemon=True).start()
    icon.run()
