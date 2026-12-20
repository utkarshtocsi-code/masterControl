"""Real hardware, OS, process, and software inventory collectors."""

import platform
import socket
import time
from typing import Any, Dict, List

import psutil

_last_net = psutil.net_io_counters()
_last_net_time = time.monotonic()


def get_system_profile() -> Dict[str, Any]:
    mem = psutil.virtual_memory()
    root_path = "C:\\" if platform.system() == "Windows" else "/"
    disk = psutil.disk_usage(root_path)

    interfaces: Dict[str, List[str]] = {}
    for iface, addrs in psutil.net_if_addrs().items():
        ips = [a.address for a in addrs if a.family in (socket.AF_INET, socket.AF_INET6)]
        if ips:
            interfaces[iface] = ips

    return {
        "hostname": socket.gethostname(),
        "os_name": platform.system(),
        "os_version": f"{platform.release()} ({platform.version()})",
        "cpu_model": platform.processor() or platform.machine(),
        "cpu_cores": psutil.cpu_count(logical=True) or 1,
        "ram_total_bytes": int(mem.total),
        "storage_total_bytes": int(disk.total),
        "storage_available_bytes": int(disk.free),
        "network_info": {"interfaces": interfaces},
        "agent_version": "1.0.0",
    }


def collect_metrics() -> Dict[str, Any]:
    global _last_net, _last_net_time
    cpu_pct = float(psutil.cpu_percent(interval=None))
    mem = psutil.virtual_memory()
    root_path = "C:\\" if platform.system() == "Windows" else "/"
    disk = psutil.disk_usage(root_path)

    now = time.monotonic()
    elapsed = max(now - _last_net_time, 0.1)
    net = psutil.net_io_counters()
    sent_bps = max(0.0, (net.bytes_sent - _last_net.bytes_sent) / elapsed)
    recv_bps = max(0.0, (net.bytes_recv - _last_net.bytes_recv) / elapsed)
    _last_net = net
    _last_net_time = now

    uptime = int(time.time() - psutil.boot_time())

    return {
        "cpu_percent": round(cpu_pct, 2),
        "ram_used_bytes": int(mem.used),
        "ram_percent": round(float(mem.percent), 2),
        "storage_used_bytes": int(disk.used),
        "storage_available_bytes": int(disk.free),
        "storage_percent": round(float(disk.percent), 2),
        "net_sent_bps": round(sent_bps, 2),
        "net_recv_bps": round(recv_bps, 2),
        "uptime_seconds": uptime,
    }


def collect_processes(limit: int = 150) -> List[Dict[str, Any]]:
    procs: List[Dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "username", "status"]):
        try:
            info = p.info
            mem_rss = info["memory_info"].rss if info.get("memory_info") else 0
            procs.append(
                {
                    "pid": info["pid"],
                    "name": info.get("name") or "unknown",
                    "cpu_percent": round(float(info.get("cpu_percent") or 0.0), 2),
                    "memory_bytes": int(mem_rss),
                    "username": info.get("username") or "",
                    "status": info.get("status") or "",
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    procs.sort(key=lambda x: x["memory_bytes"], reverse=True)
    return procs[:limit]


def collect_installed_software() -> List[Dict[str, Any]]:
    if platform.system() != "Windows":
        return []
    import winreg  # type: ignore

    items: List[Dict[str, Any]] = []
    seen = set()
    reg_paths = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for root, subkey in reg_paths:
        try:
            key = winreg.OpenKey(root, subkey)
        except OSError:
            continue
        with key:
            count = winreg.QueryInfoKey(key)[0]
            for i in range(count):
                try:
                    name_key = winreg.EnumKey(key, i)
                    with winreg.OpenKey(key, name_key) as app_key:
                        disp_name, _ = winreg.QueryValueEx(app_key, "DisplayName")
                        if not disp_name or disp_name in seen:
                            continue
                        seen.add(disp_name)
                        version = ""
                        publisher = ""
                        install_date = ""
                        try:
                            version, _ = winreg.QueryValueEx(app_key, "DisplayVersion")
                        except OSError:
                            pass
                        try:
                            publisher, _ = winreg.QueryValueEx(app_key, "Publisher")
                        except OSError:
                            pass
                        try:
                            install_date, _ = winreg.QueryValueEx(app_key, "InstallDate")
                        except OSError:
                            pass
                        items.append(
                            {
                                "name": str(disp_name)[:200],
                                "version": str(version)[:80],
                                "publisher": str(publisher)[:160],
                                "install_date": str(install_date)[:32],
                                "is_outdated": False,
                                "latest_version": "",
                            }
                        )
                except OSError:
                    continue
    items.sort(key=lambda x: x["name"].lower())
    return items
