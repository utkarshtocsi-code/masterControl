"""NEXUS ADMIN Desktop Console (PySide6 + QWebEngineView)."""

import argparse
import os
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QInputDialog, QMainWindow, QMessageBox


class NexusAdminWindow(QMainWindow):
    def __init__(self, server_url: str) -> None:
        super().__init__()
        self.server_url = server_url.rstrip("/")
        self.setWindowTitle("NEXUS ADMIN — Centralized Device Management")
        self.resize(1380, 860)

        self.webview = QWebEngineView(self)
        self.setCentralWidget(self.webview)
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
        act_about = QAction("About NEXUS ADMIN", self)
        act_about.triggered.connect(
            lambda: QMessageBox.information(
                self,
                "About NEXUS ADMIN",
                "NEXUS ADMIN v1.0.0\nCentralized Authorized Laptop Management Platform",
            )
        )
        help_menu.addAction(act_about)

    def _change_server(self) -> None:
        url, ok = QInputDialog.getText(
            self,
            "Management Server URL",
            "Enter NEXUS Management Server URL:",
            text=self.server_url,
        )
        if ok and url.strip():
            self.server_url = url.strip().rstrip("/")
            self.webview.load(QUrl(self.server_url))


def main() -> None:
    parser = argparse.ArgumentParser(description="NEXUS ADMIN Desktop Console")
    parser.add_argument(
        "--server",
        default=os.environ.get("NEXUS_SERVER_URL", "http://127.0.0.1:8443"),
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
