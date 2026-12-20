"""NEXUS ADMIN Native Desktop Console (PySide6 + QWebEngineView + System Tray)."""

import argparse
import json
import os
import platform
import subprocess
import sys
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from updater import (
    APP_VERSION,
    check_for_update,
    cleanup_old_binary,
    download_and_apply_update,
)


def _resource_path(rel_path: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / rel_path  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent / rel_path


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

    def __init__(self, server_url: str, app_icon: QIcon) -> None:
        super().__init__()
        self.server_url = server_url.rstrip("/")
        self._force_quit = False
        self.setWindowTitle("NEXUS ADMIN")
        self.setWindowIcon(app_icon)
        self.resize(1400, 880)

        self.stack = QStackedWidget(self)
        self.setCentralWidget(self.stack)

        # Page 0: Native Loading / Wake-Up Splash
        splash = QWidget(self)
        splash.setStyleSheet("background-color: #090b10; color: #f1f5f9;")
        layout = QVBoxLayout(splash)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("NEXUS ADMIN")
        title.setStyleSheet("font-size: 26px; font-weight: 700; color: #60a5fa;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel(f"Connecting to {self.server_url} ...")
        sub.setStyleSheet("font-size: 13px; color: #94a3b8; margin-top: 6px; margin-bottom: 14px;")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_label = sub

        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setFixedWidth(280)
        bar.setFixedHeight(6)
        bar.setTextVisible(False)
        bar.setStyleSheet(
            "QProgressBar { background: #1e293b; border-radius: 3px; }"
            "QProgressBar::chunk { background: #3b82f6; border-radius: 3px; }"
        )

        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addWidget(bar, alignment=Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(splash)

        # Page 1: Embedded Admin Console
        self.webview = QWebEngineView(self)
        self.webview.loadFinished.connect(self._on_load_finished)
        self.stack.addWidget(self.webview)

        self._update_signal.connect(self._on_update_result)
        self._build_menu()
        self._build_tray(app_icon)
        self.webview.load(QUrl(self.server_url))

    def _on_load_finished(self, ok: bool) -> None:
        if ok:
            self.stack.setCurrentIndex(1)
        else:
            self._loading_label.setText(
                f"Unable to reach {self.server_url}. Retrying in 5s... (Use Console -> Change Server URL if needed)"
            )
            QTimer.singleShot(5000, lambda: self.webview.load(QUrl(self.server_url)))

    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("&Console")

        act_server = QAction("Change Server URL...", self)
        act_server.triggered.connect(self._change_server)
        menu.addAction(act_server)

        act_reload = QAction("Reload", self)
        act_reload.setShortcut("Ctrl+R")
        act_reload.triggered.connect(self.webview.reload)
        menu.addAction(act_reload)

        if platform.system() == "Windows":
            act_shortcut = QAction("Create Desktop Shortcut", self)
            act_shortcut.triggered.connect(self._create_desktop_shortcut)
            menu.addAction(act_shortcut)

        menu.addSeparator()

        act_exit = QAction("Quit NEXUS ADMIN", self)
        act_exit.setShortcut("Ctrl+Q")
        act_exit.triggered.connect(self._quit_app)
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

    def _build_tray(self, app_icon: QIcon) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            return
        self.tray = QSystemTrayIcon(app_icon, self)
        self.tray.setToolTip("NEXUS ADMIN Console")
        tray_menu = QMenu(self)
        act_show = tray_menu.addAction("Open NEXUS ADMIN")
        act_show.triggered.connect(self._show_window)
        act_reload = tray_menu.addAction("Reload")
        act_reload.triggered.connect(self.webview.reload)
        tray_menu.addSeparator()
        act_quit = tray_menu.addAction("Quit")
        act_quit.triggered.connect(self._quit_app)
        self.tray.setContextMenu(tray_menu)
        self.tray.activated.connect(
            lambda reason: self._show_window()
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick
            else None
        )
        self.tray.show()

    def _show_window(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _quit_app(self) -> None:
        self._force_quit = True
        if self.tray:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if not self._force_quit and self.tray and self.tray.isVisible():
            self.hide()
            self.tray.showMessage(
                "NEXUS ADMIN",
                "Minimized to System Tray. Double-click tray icon to reopen.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            event.ignore()
        else:
            event.accept()

    def _create_desktop_shortcut(self) -> None:
        try:
            target = sys.executable if getattr(sys, "frozen", False) else str(Path(__file__).resolve())
            desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
            lnk = desktop / "NEXUS ADMIN.lnk"
            ico = _resource_path("assets/nexus_admin.ico")
            ps = (
                f'$s=(New-Object -COM WScript.Shell).CreateShortcut("{lnk}");'
                f'$s.TargetPath="{target}";'
                f'$s.IconLocation="{ico}";'
                f'$s.Save()'
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
            QMessageBox.information(self, "Shortcut Created", f"Desktop shortcut created at:\n{lnk}")
        except Exception as exc:
            QMessageBox.warning(self, "Shortcut Error", str(exc))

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
                    self._quit_app()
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
            self.stack.setCurrentIndex(0)
            self._loading_label.setText(f"Connecting to {self.server_url} ...")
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
    ico_path = _resource_path("assets/nexus_admin.ico")
    app_icon = QIcon(str(ico_path)) if ico_path.exists() else QIcon()
    app.setWindowIcon(app_icon)

    window = NexusAdminWindow(args.server, app_icon)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
