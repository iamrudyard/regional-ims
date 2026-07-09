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
from app.ui import lookups
from app.ui.utils import run_action, warn


class EmployeesTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        box = QGroupBox("Add Employee")
        form = QFormLayout(box)
        self.employee_no = QLineEdit()
        self.full_name = QLineEdit()
        self.office = QComboBox()  # UX polish: pick an office instead of typing an id
        self.position = QLineEdit()
        form.addRow("Employee No", self.employee_no)
        form.addRow("Full Name", self.full_name)
        form.addRow("Office", self.office)
        form.addRow("Position", self.position)
        save = QPushButton("Save Employee")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        form.addRow(save)
        outer.addWidget(box)

        from app.ui.widgets.data_table import DataTable
        self.table = DataTable([
            ("employee_no", "Employee No", 130),
            ("full_name", "Full Name", 240),
            ("office_name", "Office", 180),
            ("sub_office", "Sub Office", 160),
            ("position", "Position", 180),
            ("status", "Status", 100),
        ])
        self.table.set_empty_message("No employees found.")
        outer.addWidget(self.table)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        outer.addWidget(refresh)

        self.load_offices()
        self.refresh()

    def load_offices(self) -> None:
        def success(rows) -> None:
            self.office.clear()
            self.office.addItem("— None —", None)
            for row in rows:
                self.office.addItem(row["office_fou"], row["id"])

        run_action(self, lookups.offices, success)

    def refresh(self) -> None:
        run_action(self, services.employees, self.table.set_rows)

    def save(self) -> None:
        if not self.employee_no.text().strip() or not self.full_name.text().strip():
            warn(self, "Employee number and full name are required.")
            return
        data = {
            "employeeNo": self.employee_no.text().strip(),
            "fullName": self.full_name.text().strip(),
            "officeId": self.office.currentData(),
            "position": self.position.text().strip() or None,
            "status": "Active",
        }

        def success(_data) -> None:
            self.employee_no.clear()
            self.full_name.clear()
            self.position.clear()
            self.office.setCurrentIndex(0)
            self.refresh()

        run_action(self, lambda: services.create_employee(data), success)
