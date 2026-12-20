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
from security.storage import AgentStorage


def _create_tray_icon_image(color: str = "#3b82f6") -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((6, 6, 58, 58), radius=14, fill="#0f172a", outline=color, width=4)
    draw.ellipse((22, 22, 42, 42), fill=color)
    return img


def run_tray_agent(storage: AgentStorage, metrics_interval: float = 5.0) -> None:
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

    menu = pystray.Menu(
        pystray.MenuItem(lambda _i: f"Device: {cfg.get('device_name', 'Unknown')}", None, enabled=False),
        pystray.MenuItem(lambda _i: f"Status: {status_state['text']}", None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "Run on Windows Startup",
            toggle_startup,
            checked=lambda _i: is_startup_enabled(),
        ),
        pystray.MenuItem("Open Permitted Folder", open_allowed_folder),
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
    icon.run()
