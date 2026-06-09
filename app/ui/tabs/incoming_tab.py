from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui.dialogs.incoming_dialog import IncomingDialog
from app.ui.utils import run_action
from app.ui.widgets.data_table import DataTable


class IncomingTab(QWidget):
    def __init__(self, parent, user: dict[str, Any]):
        super().__init__(parent)
        self.user = user
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        toolbar = QHBoxLayout()
        title = QLabel("Incoming Deliveries")
        title.setObjectName("Section")
        toolbar.addWidget(title)
        toolbar.addStretch(1)
        refresh = QPushButton("Refresh Logs")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(refresh)
        add = QPushButton("Add Incoming")
        add.setObjectName("Primary")
        add.clicked.connect(self.open_add_incoming)
        toolbar.addWidget(add)
        outer.addLayout(toolbar)

        self.table = DataTable([
            ("date_received", "Date", 160),
            ("po_no", "PO No", 140),
            ("item_name", "Item Name", 0),
            ("qty_received", "Qty Received", 120),
            ("unit", "Unit", 90),
            ("price", "Unit Price", 110),
            ("supplier_name", "Supplier", 180),
            ("received_by_name", "Received By", 180),
        ])
        self.table.set_formatter("price", lambda v: f"{float(v or 0):,.2f}")
        outer.addWidget(self.table)

        self.refresh()

    def refresh(self) -> None:
        run_action(self, lambda: services.supply_logs(None, None, None), self.table.set_rows)

    def open_add_incoming(self) -> None:
        dialog = IncomingDialog(self, self.user)
        dialog.saved.connect(self.refresh)
        dialog.exec()
