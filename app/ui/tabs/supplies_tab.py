from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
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
from app.ui.utils import info, run_action, warn
from app.ui.widgets.data_table import DataTable


class SuppliesTab(QWidget):
    def __init__(self, parent, user: dict[str, Any]):
        super().__init__(parent)
        self.user = user
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        # --- search toolbar ---
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Search"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Stock no, item name or description…")
        self.search.returnPressed.connect(self.refresh)
        toolbar.addWidget(self.search, 1)
        search_btn = QPushButton("Search")
        search_btn.clicked.connect(self.refresh)
        toolbar.addWidget(search_btn)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.reset_and_refresh)
        toolbar.addWidget(refresh_btn)
        outer.addLayout(toolbar)

        # --- issue via RIS (UX polish: dropdowns instead of raw id entry) ---
        issue = QGroupBox("Issue Selected Supply via RIS")
        issue_layout = QVBoxLayout(issue)
        self.selected_supply_label = QLabel("Select a supply item to issue.")
        self.selected_supply_label.setObjectName("Muted")
        issue_layout.addWidget(self.selected_supply_label)
        issue_row = QHBoxLayout()
        issue_row.addWidget(QLabel("Employee"))
        self.employee = QComboBox()
        self.employee.setMinimumWidth(200)
        issue_row.addWidget(self.employee)
        issue_row.addWidget(QLabel("Office"))
        self.office = QComboBox()
        self.office.setMinimumWidth(160)
        issue_row.addWidget(self.office)
        issue_row.addWidget(QLabel("Qty"))
        self.qty = QDoubleSpinBox()
        self.qty.setRange(0, 1_000_000)
        self.qty.setDecimals(2)
        self.qty.setValue(1)
        issue_row.addWidget(self.qty)
        self.submit_button = QPushButton("Submit RIS")
        self.submit_button.setObjectName("Primary")
        self.submit_button.clicked.connect(self.issue_selected)
        issue_row.addWidget(self.submit_button)
        issue_row.addStretch(1)
        issue_layout.addLayout(issue_row)
        outer.addWidget(issue)

        # --- table ---
        self.table = DataTable([
            ("stock_no", "Stock No", 130),
            ("item_name", "Item Name", 0),
            ("qty", "Qty", 90),
            ("unit", "Unit", 100),
            ("price", "Price", 110),
            ("date_received", "Updated", 170),
        ])
        self.table.set_formatter("price", lambda v: f"{float(v or 0):,.2f}")
        self.table.set_empty_message("No supplies found.")
        self.table.selectionModel().currentChanged.connect(self._load_selected_supply)
        outer.addWidget(self.table)

        self.submit_button.setEnabled(False)
        self.load_pickers()
        self.refresh()

    def load_pickers(self) -> None:
        def employees_loaded(rows) -> None:
            self.employee.clear()
            self.employee.addItem("— Select employee —", None)
            for row in rows:
                self.employee.addItem(row["full_name"], row["employee_id"])

        def offices_loaded(rows) -> None:
            self.office.clear()
            self.office.addItem("— None —", None)
            for row in rows:
                self.office.addItem(row["office_fou"], row["id"])

        run_action(self, services.employees, employees_loaded)
        run_action(self, lookups.offices, offices_loaded)

    def reset_and_refresh(self) -> None:
        self.search.clear()
        self.refresh()

    def refresh(self) -> None:
        term = self.search.text().strip() or None
        def success(rows: list[dict[str, Any]]) -> None:
            self.table.set_rows(rows)
            self.selected_supply_label.setText("Select a supply item to issue.")
            self.submit_button.setEnabled(False)

        run_action(self, lambda: services.supplies(term), success)

    def _load_selected_supply(self, *_args: Any) -> None:
        row = self.table.selected_row()
        if not row:
            self.selected_supply_label.setText("Select a supply item to issue.")
            self.submit_button.setEnabled(False)
            return
        qty = row.get("qty") or 0
        unit = row.get("unit") or ""
        self.selected_supply_label.setText(
            f"Issuing: {row.get('stock_no') or ''} - {row.get('item_name') or ''} ({qty} {unit})"
        )
        self.submit_button.setEnabled(True)

    def issue_selected(self) -> None:
        row = self.table.selected_row()
        if not row:
            warn(self, "Select a supply item first.")
            return
        employee_id = self.employee.currentData()
        if not employee_id:
            warn(self, "Select an employee.")
            return
        qty = float(self.qty.value())
        if qty <= 0:
            warn(self, "Quantity must be greater than zero.")
            return
        amount = qty * float(row.get("price") or 0)
        payload = {
            "employeeId": employee_id,
            "officeId": self.office.currentData(),
            "items": [{
                "supplyId": row["supply_id"],
                "stockNo": row["stock_no"],
                "itemName": row["item_name"],
                "requestedQty": qty,
                "unit": row.get("unit") or "Piece",
                "amount": amount,
            }],
        }

        def success(data: dict[str, Any]) -> None:
            info(self, f"RIS saved: {data['ris_no']}")
            self.refresh()

        run_action(self, lambda: services.create_ris(payload, self.user["user_id"]), success)
