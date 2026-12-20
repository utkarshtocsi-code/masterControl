"""NEXUS ADMIN Desktop Console (PySide6 + QWebEngineView)."""

import argparse
import json
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QAction
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QInputDialog, QMainWindow, QMessageBox

from updater import (
    APP_VERSION,
    check_for_update,
    cleanup_old_binary,
    download_and_apply_update,
)


def _config_file() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    d = base / "NexusAdminConsole"
    d.mkdir(parents=True, exist_ok=True)
    return d / "config.json"


def _load_saved_url() -> str:
    cfg = _config_file()
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            if data.get("server_url"):
                return str(data["server_url"])
        except Exception:
            pass
    return os.environ.get("NEXUS_SERVER_URL", "https://nexus-admin-server-c5ae.onrender.com")


def _save_url(url: str) -> None:
    _config_file().write_text(json.dumps({"server_url": url}, indent=2), encoding="utf-8")


class NexusAdminWindow(QMainWindow):
    _update_signal = Signal(bool, object)

    def __init__(self, server_url: str) -> None:
        super().__init__()
        self.server_url = server_url.rstrip("/")
        self.setWindowTitle("NEXUS ADMIN — Centralized Device Management")
        self.resize(1380, 860)

        self.webview = QWebEngineView(self)
        self.setCentralWidget(self.webview)
        self._update_signal.connect(self._on_update_result)
        self._build_menu()
        self.webview.load(QUrl(self.server_url))

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("&Console")

        act_server = QAction("Change Server URL...", self)
        act_server.triggered.connect(self._change_server)
        menu.addAction(act_server)

        act_reload = QAction("Reload", self)
        act_reload.setShortcut("Ctrl+R")
        act_reload.triggered.connect(self.webview.reload)
        menu.addAction(act_reload)

        menu.addSeparator()

        act_exit = QAction("Exit", self)
        act_exit.setShortcut("Ctrl+Q")
        act_exit.triggered.connect(self.close)
        menu.addAction(act_exit)

        help_menu = self.menuBar().addMenu("&Help")
        act_update = QAction("Check for Updates...", self)
        act_update.triggered.connect(lambda: self._check_updates(manual=True))
        help_menu.addAction(act_update)

        act_about = QAction("About NEXUS ADMIN", self)
        act_about.triggered.connect(
            lambda: QMessageBox.information(
                self,
                "About NEXUS ADMIN",
                f"NEXUS ADMIN v{APP_VERSION}\nCentralized Authorized Laptop Management Platform",
            )
        )
        help_menu.addAction(act_about)

        QTimer.singleShot(3000, lambda: self._check_updates(manual=False))

    def _check_updates(self, manual: bool = False) -> None:
        def worker() -> None:
            try:
                res = check_for_update("NexusAdminConsole.exe")
                self._update_signal.emit(manual, res)
            except Exception as exc:
                self._update_signal.emit(manual, exc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_result(self, manual: bool, payload: object) -> None:
        if isinstance(payload, Exception):
            if manual:
                QMessageBox.warning(self, "Update Check Failed", str(payload))
            return
        if payload is None:
            if manual:
                QMessageBox.information(
                    self, "Updates", f"You are running the latest version (v{APP_VERSION})."
                )
            return
        ver, url, csum = payload  # type: ignore[misc]
        self._prompt_install_update(ver, url, csum)

    def _prompt_install_update(self, ver: str, url: str, csum: str | None) -> None:
        ans = QMessageBox.question(
            self,
            "Update Available",
            f"NEXUS ADMIN v{ver} is available (current: v{APP_VERSION}).\nDownload, verify, and restart now?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            try:
                if download_and_apply_update("NexusAdminConsole.exe", url, csum):
                    QApplication.quit()
                else:
                    QMessageBox.information(
                        self,
                        "Update Info",
                        "Auto-update applies automatically when running the packaged NexusAdminConsole.exe.",
                    )
            except Exception as exc:
                QMessageBox.critical(self, "Update Failed", str(exc))

    def _change_server(self) -> None:
        url, ok = QInputDialog.getText(
            self,
            "Management Server URL",
            "Enter NEXUS Management Server URL:",
            text=self.server_url,
        )
        if ok and url.strip():
            self.server_url = url.strip().rstrip("/")
            _save_url(self.server_url)
            self.webview.load(QUrl(self.server_url))


def main() -> None:
    cleanup_old_binary()
    parser = argparse.ArgumentParser(description="NEXUS ADMIN Desktop Console")
    parser.add_argument(
        "--server",
        default=_load_saved_url(),
        help="NEXUS Management Server URL",
    )
    args, qt_args = parser.parse_known_args()

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("NEXUS ADMIN")
    window = NexusAdminWindow(args.server)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
