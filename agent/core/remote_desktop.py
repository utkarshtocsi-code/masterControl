"""Authorized screen capture and remote mouse/keyboard controller for NEXUS Agent."""

import base64
import io
import threading
from typing import Any, Dict, Tuple

import mss
from PIL import Image
from pynput.keyboard import Controller as KeyboardController, Key
from pynput.mouse import Button, Controller as MouseController

_KEY_MAP = {
    "Enter": Key.enter,
    "Backspace": Key.backspace,
    "Tab": Key.tab,
    "Escape": Key.esc,
    " ": Key.space,
    "ArrowUp": Key.up,
    "ArrowDown": Key.down,
    "ArrowLeft": Key.left,
    "ArrowRight": Key.right,
    "Delete": Key.delete,
    "Home": Key.home,
    "End": Key.end,
    "PageUp": Key.page_up,
    "PageDown": Key.page_down,
    "Shift": Key.shift,
    "Control": Key.ctrl,
    "Alt": Key.alt,
    "Meta": Key.cmd,
    "CapsLock": Key.caps_lock,
    "F1": Key.f1,
    "F2": Key.f2,
    "F3": Key.f3,
    "F4": Key.f4,
    "F5": Key.f5,
    "F6": Key.f6,
    "F7": Key.f7,
    "F8": Key.f8,
    "F9": Key.f9,
    "F10": Key.f10,
    "F11": Key.f11,
    "F12": Key.f12,
}

_BUTTON_MAP = {
    0: Button.left,
    1: Button.middle,
    2: Button.right,
}


class RemoteDesktopController:
    def __init__(self) -> None:
        self.active = False
        self.session_uid: str = ""
        self.admin_username: str = ""
        self._lock = threading.Lock()
        self._mouse = MouseController()
        self._keyboard = KeyboardController()
        self._screen_rect: Tuple[int, int, int, int] = (0, 0, 1920, 1080)

    def start(self, session_uid: str, admin_username: str) -> None:
        with self._lock:
            self.session_uid = session_uid
            self.admin_username = admin_username
            self.active = True
        print(
            f"[NEXUS AGENT NOTICE] Authorized remote desktop session started by {admin_username}",
            flush=True,
        )

    def stop(self) -> None:
        with self._lock:
            was_active = self.active
            self.active = False
            self.session_uid = ""
        if was_active:
            print("[NEXUS AGENT NOTICE] Remote desktop session ended.", flush=True)

    def capture_frame(self, max_width: int = 1280, quality: int = 55) -> Dict[str, Any]:
        with mss.mss() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            self._screen_rect = (mon["left"], mon["top"], mon["width"], mon["height"])
            shot = sct.grab(mon)
            img = Image.frombytes("RGB", shot.size, shot.rgb)

        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.BILINEAR)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=False)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return {"image_b64": b64, "width": img.width, "height": img.height}

    def apply_input(self, event: Dict[str, Any]) -> None:
        if not self.active:
            return
        etype = event.get("type")
        left, top, width, height = self._screen_rect

        def _abs_pos() -> Tuple[int, int]:
            xn = max(0.0, min(1.0, float(event.get("x", 0.0))))
            yn = max(0.0, min(1.0, float(event.get("y", 0.0))))
            return (left + int(xn * width), top + int(yn * height))

        if etype == "move":
            self._mouse.position = _abs_pos()
        elif etype == "mousedown":
            self._mouse.position = _abs_pos()
            btn = _BUTTON_MAP.get(int(event.get("button", 0)), Button.left)
            self._mouse.press(btn)
        elif etype == "mouseup":
            self._mouse.position = _abs_pos()
            btn = _BUTTON_MAP.get(int(event.get("button", 0)), Button.left)
            self._mouse.release(btn)
        elif etype == "dblclick":
            self._mouse.position = _abs_pos()
            self._mouse.click(Button.left, 2)
        elif etype == "scroll":
            self._mouse.position = _abs_pos()
            dy = float(event.get("dy", 0.0))
            step = -1 if dy > 0 else 1 if dy < 0 else 0
            if step:
                self._mouse.scroll(0, step * 2)
        elif etype in ("keydown", "keyup"):
            raw_key = str(event.get("key", ""))
            mapped = _KEY_MAP.get(raw_key)
            if mapped is None and len(raw_key) == 1:
                mapped = raw_key
            if mapped is not None:
                try:
                    if etype == "keydown":
                        self._keyboard.press(mapped)
                    else:
                        self._keyboard.release(mapped)
                except Exception:
                    pass
