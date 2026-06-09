from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app import services
from app.ui.constants import APP_SUBTITLE, APP_TITLE
from app.ui.settings import load_login_preferences, save_login_preferences
from app.ui.utils import run_action


class LoginDialog(QDialog):
    """Modal sign-in. On success, self.user holds the authenticated user."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.user: dict[str, Any] | None = None
        self.setWindowTitle(APP_TITLE)
        self.setModal(True)
        self.setFixedWidth(420)

        remembered_username, remember = load_login_preferences()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 28, 28, 28)

        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(8)

        title = QLabel(APP_TITLE)
        title.setObjectName("Header")
        subtitle = QLabel(APP_SUBTITLE)
        subtitle.setObjectName("SubHeader")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(12)

        layout.addWidget(QLabel("Username"))
        self.username = QLineEdit(remembered_username)
        layout.addWidget(self.username)

        layout.addSpacing(6)
        layout.addWidget(QLabel("Password"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.returnPressed.connect(self.sign_in)
        layout.addWidget(self.password)

        layout.addSpacing(8)
        self.remember = QCheckBox("Remember me")
        self.remember.setChecked(remember)
        layout.addWidget(self.remember)

        layout.addSpacing(12)
        sign_in = QPushButton("Sign in")
        sign_in.setObjectName("Primary")
        sign_in.clicked.connect(self.sign_in)
        layout.addWidget(sign_in)

        outer.addWidget(card)

        if remembered_username.strip():
            self.password.setFocus()
        else:
            self.username.setFocus()

    def sign_in(self) -> None:
        username = self.username.text().strip()
        password = self.password.text()

        def action() -> dict[str, Any]:
            data = services.login(username, password)
            user = data["user"]
            return {
                "user_id": user["userId"],
                "full_name": user["fullName"],
                "role": user["role"],
            }

        def success(user: dict[str, Any]) -> None:
            save_login_preferences(username, self.remember.isChecked())
            self.user = user
            self.accept()

        run_action(self, action, success)
