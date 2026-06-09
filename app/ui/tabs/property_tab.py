from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui import lookups
from app.ui.utils import confirm, info, run_action, warn
from app.ui.widgets.data_table import DataTable


class PropertyTab(QWidget):
    def __init__(self, parent, user: dict[str, Any]):
        super().__init__(parent)
        self.user = user
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        actions = QGroupBox("Update Selected Property")
        grid = QGridLayout(actions)
        grid.addWidget(QLabel("Custodian"), 0, 0)
        self.custodian = QComboBox()
        self.custodian.setMinimumWidth(180)
        grid.addWidget(self.custodian, 0, 1)
        grid.addWidget(QLabel("Office"), 0, 2)
        self.office = QComboBox()
        self.office.setMinimumWidth(160)
        grid.addWidget(self.office, 0, 3)
        grid.addWidget(QLabel("Status"), 0, 4)
        self.status = QComboBox()
        self.status.addItems(["Available", "Assigned", "Returned", "Disposed"])
        self.status.setCurrentText("Assigned")
        grid.addWidget(self.status, 0, 5)
        grid.addWidget(QLabel("Condition"), 1, 0)
        self.condition = QComboBox()
        self.condition.addItems(["Serviceable", "Unserviceable"])
        grid.addWidget(self.condition, 1, 1)
        grid.addWidget(QLabel("Remarks"), 1, 2)
        self.remarks = QLineEdit()
        grid.addWidget(self.remarks, 1, 3, 1, 3)

        buttons = QHBoxLayout()
        save = QPushButton("Save")
        save.setObjectName("Primary")
        save.clicked.connect(self.update_selected)
        delete = QPushButton("Delete")
        delete.setObjectName("Danger")
        delete.clicked.connect(self.delete_selected)
        buttons.addWidget(save)
        buttons.addWidget(delete)
        buttons.addStretch(1)
        grid.addLayout(buttons, 2, 0, 1, 6)
        outer.addWidget(actions)

        self.table = DataTable([
            ("property_no", "Property No", 160),
            ("item_name", "Item Name", 0),
            ("custodian", "Custodian", 100),
            ("item_condition", "Condition", 130),
            ("item_status", "Status", 120),
            ("parent_property_id", "Parent ID", 100),
        ])
        outer.addWidget(self.table)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        outer.addWidget(refresh)

        self.load_pickers()
        self.refresh()

    def load_pickers(self) -> None:
        def employees_loaded(rows) -> None:
            self.custodian.clear()
            self.custodian.addItem("— Unassigned —", None)
            for row in rows:
                self.custodian.addItem(row["full_name"], row["employee_id"])

        def offices_loaded(rows) -> None:
            self.office.clear()
            self.office.addItem("— None —", None)
            for row in rows:
                self.office.addItem(row["office_fou"], row["id"])

        run_action(self, services.employees, employees_loaded)
        run_action(self, lookups.offices, offices_loaded)

    def refresh(self) -> None:
        run_action(self, lambda: services.properties(None), self.table.set_rows)

    def update_selected(self) -> None:
        row = self.table.selected_row()
        if not row:
            warn(self, "Select a property item first.")
            return
        payload = {
            "custodianId": self.custodian.currentData(),
            "officeId": self.office.currentData(),
            "itemStatus": self.status.currentText(),
            "itemCondition": self.condition.currentText(),
            "remarks": self.remarks.text().strip() or None,
        }

        def success(_data) -> None:
            info(self, "Property updated.")
            self.refresh()

        run_action(
            self,
            lambda: services.update_property(row["property_id"], payload, self.user["user_id"]),
            success,
        )

    def delete_selected(self) -> None:
        row = self.table.selected_row()
        if not row:
            warn(self, "Select a property item first.")
            return
        if not confirm(self, "Delete selected property record?"):
            return
        run_action(
            self,
            lambda: services.delete_property(row["property_id"]),
            lambda _data: self.refresh(),
        )
