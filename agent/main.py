"""NEXUS Device Agent CLI, GUI Setup Wizard, and System Tray Runner."""

import argparse
import asyncio
import os
import sys
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from communication.client import enroll_and_wait, run_agent_loop  # noqa: E402
from core.startup import disable_startup, enable_startup, is_startup_enabled  # noqa: E402
from security.storage import AgentStorage  # noqa: E402


def _launch_default(storage: AgentStorage) -> None:
    cfg = storage.load_config()
    token = storage.load_token()
    if cfg.get("server_url") and token:
        from tray_app import run_tray_agent

        run_tray_agent(storage)
    else:
        from gui_setup import launch_setup_wizard
        from tray_app import run_tray_agent

        launch_setup_wizard(storage, on_enrolled=lambda: run_tray_agent(storage))


def main() -> None:
    if len(sys.argv) == 1:
        _launch_default(AgentStorage())
        return

    parser = argparse.ArgumentParser(description="NEXUS ADMIN Authorized Device Agent")
    parser.add_argument("--config-dir", type=Path, default=None, help="Custom config directory")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("setup", help="Launch GUI Setup & Enrollment Wizard")
    sub.add_parser("tray", help="Run visible System Tray Agent")

    p_enroll = sub.add_parser("enroll", help="Enroll this device via CLI")
    p_enroll.add_argument("--server", required=True, help="Management Server URL")
    p_enroll.add_argument("--name", default="", help="Friendly device name")
    p_enroll.add_argument("--code", default="", help="Organization enrollment code")
    p_enroll.add_argument(
        "--allowed-path",
        action="append",
        dest="allowed_paths",
        default=[],
        help="Permitted directory for remote file management (repeatable)",
    )
    p_enroll.add_argument("--startup", action="store_true", help="Enable Windows Startup Apps entry")
    p_enroll.add_argument("--insecure", action="store_true", help="Skip TLS verification (dev only)")

    p_run = sub.add_parser("run", help="Run the NEXUS Device Agent in console")
    p_run.add_argument("--interval", type=float, default=5.0, help="Metrics interval in seconds")

    sub.add_parser("status", help="Show current enrollment and startup status")
    sub.add_parser("uninstall", help="Remove startup entry, local configuration, and credentials")

    args = parser.parse_args()
    storage = AgentStorage(args.config_dir)

    if args.command == "setup":
        from gui_setup import launch_setup_wizard
        from tray_app import run_tray_agent

        launch_setup_wizard(storage, on_enrolled=lambda: run_tray_agent(storage))
    elif args.command == "tray":
        from tray_app import run_tray_agent

        run_tray_agent(storage)
    elif args.command == "enroll":
        allowed = args.allowed_paths or [os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"))]
        enroll_and_wait(
            storage=storage,
            server_url=args.server,
            device_name=args.name,
            allowed_paths=allowed,
            enrollment_code=args.code,
            verify_tls=not args.insecure,
        )
        if args.startup:
            enable_startup()
            print("[NEXUS AGENT] Registered in Windows Startup Apps.")
    elif args.command == "run":
        try:
            asyncio.run(run_agent_loop(storage, metrics_interval=args.interval))
        except KeyboardInterrupt:
            print("[NEXUS AGENT] Stopped by user.")
    elif args.command == "status":
        cfg = storage.load_config()
        has_token = storage.load_token() is not None
        print(f"Config dir : {storage.base_dir}")
        print(f"Server URL : {cfg.get('server_url', '(not enrolled)')}")
        print(f"Device UID : {cfg.get('device_uid', '(none)')}")
        print(f"Device Name: {cfg.get('device_name', '(none)')}")
        print(f"Credentials: {'Present (DPAPI protected)' if has_token else 'None'}")
        print(f"Startup App: {'Enabled' if is_startup_enabled() else 'Disabled'}")
        print(f"Allowed    : {cfg.get('allowed_paths', [])}")
    elif args.command == "uninstall":
        disable_startup()
        storage.clear_all()
        print("[NEXUS AGENT] Startup entry, local configuration, and credentials removed.")


if __name__ == "__main__":
    main()
