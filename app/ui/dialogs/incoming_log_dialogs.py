"""Dialogs for received incoming log rows: receive history and consumable edit."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app import services
from app.ui.utils import round_money, run_action, safe_float, to_whole_number, warn
from app.ui.widgets.data_table import DataTable


def _date_only(value: Any) -> str:
    return str(value or "")[:10]


class ReceiveHistoryDialog(QDialog):
    """Every receipt of the same item (name + category + type) across POs."""

    def __init__(self, parent, log_row: dict[str, Any]):
        super().__init__(parent)
        self.setWindowTitle(f"Receive History — {log_row.get('item_name') or ''}")
        self.setModal(True)
        self.resize(980, 480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        heading = QLabel(f"{log_row.get('item_name') or ''}")
        heading.setObjectName("Section")
        outer.addWidget(heading)
        sub = QLabel("All receipts of this item, newest first, with the supplier and price of each delivery.")
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        outer.addWidget(sub)

        self.table = DataTable([
            ("date_received", "Date", 110),
            ("po_no", "PO No", 120),
            ("supplier_name", "Supplier", 180),
            ("po_qty", "PO Qty", 70),
            ("po_unit", "PO Unit", 80),
            ("conversion_factor", "Conv.", 60),
            ("qty_received", "Qty Received", 100),
            ("unit", "Unit", 70),
            ("price", "Unit Price", 90),
            ("po_unit_price", "PO Unit Price", 100),
            ("invoice_no", "Invoice", 110),
            ("received_by_name", "Received By", 0),
        ])
        self.table.set_formatter("price", lambda v: f"{safe_float(v):,.2f}")
        self.table.set_formatter("po_unit_price", lambda v: f"{safe_float(v):,.2f}")
        self.table.set_formatter("date_received", _date_only)
        self.table.set_empty_message("No receive history found.")
        outer.addWidget(self.table, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        footer.addWidget(close)
        outer.addLayout(footer)

        run_action(self, lambda: services.supply_log_history(log_row["log_id"]), self.table.set_rows)


class EditIncomingLogDialog(QDialog):
    """Edit a consumable receive log; inventory balances are adjusted to match."""

    saved = Signal()

    def __init__(self, parent, log_row: dict[str, Any]):
        super().__init__(parent)
        self.log_row = log_row
        self.setWindowTitle(f"Edit Incoming — {log_row.get('item_name') or ''}")
        self.setModal(True)
        self.setMinimumWidth(560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(10)

        self.item_name = QLineEdit(log_row.get("item_name") or "")

        self.category_combo = QComboBox()
        self.category_combo.addItem("", None)
        for cat in services.categories():
            self.category_combo.addItem(cat["cat_name"], cat["cat_id"])
        if log_row.get("category_id"):
            idx = self.category_combo.findData(log_row["category_id"])
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)

        self.date_received = QDateEdit()
        self.date_received.setCalendarPopup(True)
        self.date_received.setDisplayFormat("yyyy-MM-dd")
        current_date = QDate.fromString(_date_only(log_row.get("date_received")), "yyyy-MM-dd")
        self.date_received.setDate(current_date if current_date.isValid() else QDate.currentDate())

        self.po_qty = QLineEdit(str(to_whole_number(log_row.get("po_qty"))))
        self.po_unit = QLineEdit(log_row.get("po_unit") or "")
        self.conv_factor = QLineEdit(str(max(1, to_whole_number(log_row.get("conversion_factor"), 1))))
        self.unit = QLineEdit(log_row.get("unit") or "")
        self.po_price = QLineEdit(f"{safe_float(log_row.get('po_unit_price') or log_row.get('price')):.2f}")
        self.invoice_no = QLineEdit(log_row.get("invoice_no") or "")

        self.qty_received_value = QLabel("")
        self.qty_received_value.setObjectName("Section")
        for widget in (self.po_qty, self.conv_factor, self.unit):
            widget.textChanged.connect(self._update_computed)

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        form.addWidget(QLabel("Item Name"), 0, 0)
        form.addWidget(self.item_name, 0, 1, 1, 3)
        form.addWidget(QLabel("Category"), 1, 0)
        form.addWidget(self.category_combo, 1, 1)
        form.addWidget(QLabel("Date Received"), 1, 2)
        form.addWidget(self.date_received, 1, 3)
        form.addWidget(QLabel("PO Qty"), 2, 0)
        form.addWidget(self.po_qty, 2, 1)
        form.addWidget(QLabel("PO Unit"), 2, 2)
        form.addWidget(self.po_unit, 2, 3)
        form.addWidget(QLabel("Conversion Factor"), 3, 0)
        form.addWidget(self.conv_factor, 3, 1)
        form.addWidget(QLabel("Received Unit"), 3, 2)
        form.addWidget(self.unit, 3, 3)
        form.addWidget(QLabel("PO Unit Price"), 4, 0)
        form.addWidget(self.po_price, 4, 1)
        form.addWidget(QLabel("Invoice No"), 4, 2)
        form.addWidget(self.invoice_no, 4, 3)
        form.addWidget(QLabel("Qty Received"), 5, 0)
        form.addWidget(self.qty_received_value, 5, 1, 1, 3)
        outer.addLayout(form)

        note = QLabel(
            "Saving adjusts the supply inventory balance to match the new quantity "
            "and records an adjustment movement."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        outer.addWidget(note)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        footer.addWidget(cancel)
        footer.addWidget(save)
        outer.addLayout(footer)

        self._update_computed()

    def _update_computed(self) -> None:
        qty = max(0, to_whole_number(self.po_qty.text())) * max(1, to_whole_number(self.conv_factor.text(), 1))
        self.qty_received_value.setText(f"{qty:,} {self.unit.text().strip()}".strip())

    def _save(self) -> None:
        name = self.item_name.text().strip()
        if not name:
            warn(self, "Item name is required.")
            return
        po_qty = to_whole_number(self.po_qty.text())
        if po_qty <= 0:
            warn(self, "PO Qty must be a whole number greater than zero.")
            return
        factor = to_whole_number(self.conv_factor.text(), 0)
        if factor <= 0:
            warn(self, "Conversion Factor must be a whole number of at least 1.")
            return
        payload = {
            "itemName": name,
            "categoryId": self.category_combo.currentData(),
            "dateReceived": self.date_received.date().toString("yyyy-MM-dd"),
            "poQty": po_qty,
            "poUnit": self.po_unit.text().strip() or None,
            "conversionFactor": factor,
            "qtyReceived": po_qty * factor,
            "unit": self.unit.text().strip() or self.po_unit.text().strip() or None,
            "poUnitPrice": round_money(self.po_price.text()),
            "invoiceNo": self.invoice_no.text().strip() or None,
        }

        def success(_data: dict[str, Any]) -> None:
            self.saved.emit()
            self.accept()

        run_action(self, lambda: services.update_supply_log(self.log_row["log_id"], payload), success)
