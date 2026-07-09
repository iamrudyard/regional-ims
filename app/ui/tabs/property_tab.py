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
        self.selected_label = QLabel("Select a property record to update.")
        self.selected_label.setObjectName("Muted")
        grid.addWidget(self.selected_label, 0, 0, 1, 6)

        grid.addWidget(QLabel("Custodian"), 1, 0)
        self.custodian = QComboBox()
        self.custodian.setMinimumWidth(180)
        grid.addWidget(self.custodian, 1, 1)
        grid.addWidget(QLabel("Office"), 1, 2)
        self.office = QComboBox()
        self.office.setMinimumWidth(160)
        grid.addWidget(self.office, 1, 3)
        grid.addWidget(QLabel("Status"), 1, 4)
        self.status = QComboBox()
        self.status.addItems(["Available", "Assigned", "Returned", "Disposed"])
        self.status.setCurrentText("Assigned")
        grid.addWidget(self.status, 1, 5)
        grid.addWidget(QLabel("Condition"), 2, 0)
        self.condition = QComboBox()
        self.condition.addItems(["Serviceable", "Unserviceable"])
        grid.addWidget(self.condition, 2, 1)
        grid.addWidget(QLabel("Remarks"), 2, 2)
        self.remarks = QLineEdit()
        grid.addWidget(self.remarks, 2, 3, 1, 3)

        buttons = QHBoxLayout()
        self.save_button = QPushButton("Save")
        self.save_button.setObjectName("Primary")
        self.save_button.clicked.connect(self.update_selected)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setObjectName("Danger")
        self.delete_button.clicked.connect(self.delete_selected)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        grid.addLayout(buttons, 3, 0, 1, 6)
        outer.addWidget(actions)

        self.table = DataTable([
            ("property_no", "Property No", 160),
            ("item_name", "Item Name", 0),
            ("custodian", "Custodian", 100),
            ("item_condition", "Condition", 130),
            ("item_status", "Status", 120),
            ("parent_property_id", "Parent ID", 100),
        ])
        self.table.set_empty_message("No property records found.")
        self.table.selectionModel().currentChanged.connect(self._load_selected_property)
        outer.addWidget(self.table)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        outer.addWidget(refresh)

        self.load_pickers()
        self._set_actions_enabled(False)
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
        def success(rows: list[dict[str, Any]]) -> None:
            self.table.set_rows(rows)
            self.selected_label.setText("Select a property record to update.")
            self.selected_label.setObjectName("Muted")
            self.remarks.clear()
            self._set_actions_enabled(False)

        run_action(self, lambda: services.properties(None), success)

    def _load_selected_property(self, *_args: Any) -> None:
        row = self.table.selected_row()
        if not row:
            self.selected_label.setText("Select a property record to update.")
            self._set_actions_enabled(False)
            return
        self.selected_label.setText(
            f"Editing: {row.get('property_no') or ''} - {row.get('item_name') or ''}"
        )
        self._set_combo_data(self.custodian, row.get("employee_id"))
        self._set_combo_data(self.office, row.get("office_id"))
        self._set_combo_text(self.status, row.get("item_status"))
        self._set_combo_text(self.condition, row.get("item_condition"))
        self.remarks.clear()
        self._set_actions_enabled(True)

    def _set_actions_enabled(self, enabled: bool) -> None:
        self.save_button.setEnabled(enabled)
        self.delete_button.setEnabled(enabled)
        for widget in (self.custodian, self.office, self.status, self.condition, self.remarks):
            widget.setEnabled(enabled)

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: Any) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    @staticmethod
    def _set_combo_text(combo: QComboBox, value: Any) -> None:
        text = str(value or "")
        index = combo.findText(text)
        if index >= 0:
            combo.setCurrentIndex(index)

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
