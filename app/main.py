from __future__ import annotations

import sys

# Allow running this file directly (e.g. IDE "Run" button) as well as via
# `python -m app.main`. When run as a script, the project root is not on
# sys.path, so `import app` would fail — add it before importing app.* .
if __package__ in (None, ""):
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QMessageBox

from app.core.database import query
from app.services.auth import ensure_admin_user
from app.ui.constants import APP_TITLE
from app.ui.theme import build_stylesheet
from app.ui.views.login_dialog import LoginDialog
from app.ui.views.main_window import MainWindow


def boot() -> None:
    """Verify the database connection and seed the bootstrap admin."""
    query("SELECT 1")
    ensure_admin_user()


class AppController:
    """Owns the login -> main window -> logout lifecycle."""

    def __init__(self) -> None:
        self.window: MainWindow | None = None

    def start(self) -> bool:
        return self.show_login()

    def show_login(self) -> bool:
        dialog = LoginDialog()
        if dialog.exec() != LoginDialog.Accepted or not dialog.user:
            return False
        self.show_main(dialog.user)
        return True

    def show_main(self, user: dict) -> None:
        self.window = MainWindow(user, on_logout=self.handle_logout)
        self.window.show()

    def handle_logout(self) -> None:
        if self.window is not None:
            self.window.close()
            self.window = None
        if not self.show_login():
            QApplication.instance().quit()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setStyleSheet(build_stylesheet())

    try:
        boot()
    except Exception as exc:  # noqa: BLE001 - show a friendly startup error
        QMessageBox.critical(None, APP_TITLE, f"Could not connect to the database.\n\n{exc}")
        sys.exit(1)

    controller = AppController()
    if not controller.start():
        sys.exit(0)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
