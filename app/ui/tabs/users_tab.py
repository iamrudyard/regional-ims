from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui.utils import run_action, warn
from app.ui.widgets.data_table import DataTable


class UsersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        box = QGroupBox("Add User")
        form = QFormLayout(box)
        self.full_name = QLineEdit()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.role = QComboBox()
        self.role.addItems(["User", "Admin"])
        form.addRow("Full Name", self.full_name)
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        form.addRow("Role", self.role)
        save = QPushButton("Save User")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        form.addRow(save)
        outer.addWidget(box)

        self.table = DataTable([
            ("full_name", "Full Name", 240),
            ("username", "Username", 160),
            ("role", "Role", 100),
            ("position", "Position", 180),
            ("status", "Status", 100),
        ])
        self.table.set_empty_message("No users found.")
        outer.addWidget(self.table)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        outer.addWidget(refresh)

        self.refresh()

    def refresh(self) -> None:
        run_action(self, services.users, self.table.set_rows)

    def save(self) -> None:
        if not (self.full_name.text().strip() and self.username.text().strip() and self.password.text()):
            warn(self, "Full name, username, and password are required.")
            return
        payload = {
            "fullName": self.full_name.text().strip(),
            "username": self.username.text().strip(),
            "password": self.password.text(),
            "role": self.role.currentText(),
            "status": "Active",
        }

        def success(_data) -> None:
            self.full_name.clear()
            self.username.clear()
            self.password.clear()
            self.role.setCurrentIndex(0)
            self.refresh()

        run_action(self, lambda: services.create_user(payload), success)
