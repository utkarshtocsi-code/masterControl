"""Visible Windows Startup Apps registration (HKCU Run key)."""

import platform
import sys
from pathlib import Path

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "NEXUS Device Agent"


def get_agent_launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" tray'
    script = Path(__file__).resolve().parents[1] / "main.py"
    python_exe = sys.executable
    if python_exe.lower().endswith("python.exe"):
        pythonw = Path(python_exe).with_name("pythonw.exe")
        if pythonw.exists():
            python_exe = str(pythonw)
    return f'"{python_exe}" "{script}" tray'


def is_startup_enabled() -> bool:
    if platform.system() != "Windows":
        return False
    import winreg  # type: ignore

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_VALUE_NAME)
            return True
    except OSError:
        return False


def enable_startup() -> bool:
    if platform.system() != "Windows":
        return False
    import winreg  # type: ignore

    cmd = get_agent_launch_command()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, APP_VALUE_NAME, 0, winreg.REG_SZ, cmd)
    return True


def disable_startup() -> bool:
    if platform.system() != "Windows":
        return False
    import winreg  # type: ignore

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_VALUE_NAME)
        return True
    except FileNotFoundError:
        return False
