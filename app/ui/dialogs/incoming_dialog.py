from __future__ import annotations

from typing import Any

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app import services
from app.core.errors import ApiError
from app.ui.utils import (
    PROPERTY_TYPE_TOKENS,
    info,
    normalize_token,
    normalize_words,
    parse_serial_numbers,
    round_money,
    run_action,
    safe_float,
    suggest_short_item_name,
    to_whole_number,
    warn,
)

# Editable grid columns.
COL_ITEM = 0
COL_STOCK = 1
COL_CATEGORY = 2
COL_PO_UNIT = 3
COL_PO_QTY = 4
COL_PO_PRICE = 5
COL_TOTAL = 6
COL_TYPE = 7
COL_SERIALS = 8
COL_REMOVE = 9

HEADERS = [
    "Item Name", "Stock Number", "Category", "PO Unit", "PO Qty",
    "PO Unit Price", "Total Amount", "Item Type", "Serial Number", "Action",
]
EDITABLE_TEXT_COLS = {COL_ITEM, COL_PO_QTY, COL_PO_PRICE, COL_SERIALS}

MAX_ITEM_NAME_LEN = 50
MAX_SERIALS = 8


class IncomingDialog(QDialog):
    """Find a PO, review/adjust its line items, then post them to inventory."""

    saved = Signal()

    def __init__(self, parent, user: dict[str, Any]):
        super().__init__(parent)
        self.user = user
        self.setWindowTitle("Add Incoming Supply")
        self.resize(1180, 720)
        self.setModal(True)

        self.purchase_order: dict[str, Any] | None = None
        self.items: list[dict[str, Any]] = []
        self._loading = False

        # Lookups for the inline pickers.
        self.stock_numbers = services.stock_numbers()
        self.categories = services.categories()

        self._build()

    # --------------------------------------------------------------- build
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        # PO search
        search = QGroupBox("Find Purchase Order")
        search_row = QHBoxLayout(search)
        search_row.addWidget(QLabel("PO Number"))
        self.po_no = QLineEdit()
        self.po_no.setMaxLength(20)
        self.po_no.setMaximumWidth(self.po_no.fontMetrics().horizontalAdvance("0" * 20) + 24)
        self.po_no.returnPressed.connect(self.find_purchase_order)
        search_row.addWidget(self.po_no)
        btn = QPushButton("Find")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.find_purchase_order)
        search_row.addWidget(btn)
        search_row.addStretch(1)
        outer.addWidget(search)

        # Supplier-linked hint (populated after Find)
        self.supplier_info = QLabel("")
        self.supplier_info.setObjectName("Muted")
        outer.addWidget(self.supplier_info)

        # PO details
        self.supplier_name = QLineEdit(); self.supplier_name.setReadOnly(True)
        self.place_of_delivery = QLineEdit(); self.place_of_delivery.setReadOnly(True)
        self.mode_of_procurement = QLineEdit(); self.mode_of_procurement.setReadOnly(True)
        self.date_received = QDateEdit()
        self.date_received.setCalendarPopup(True)
        self.date_received.setDisplayFormat("yyyy-MM-dd")
        self.date_received.setDate(QDate.currentDate())
        self.invoice_no = QLineEdit()

        # Row 1: Supplier | Place of Delivery | Mode of Procurement
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        row1.addWidget(QLabel("Supplier"))
        row1.addWidget(self.supplier_name, 2)
        row1.addWidget(QLabel("Place of Delivery"))
        row1.addWidget(self.place_of_delivery, 2)
        row1.addWidget(QLabel("Mode of Procurement"))
        row1.addWidget(self.mode_of_procurement, 1)
        outer.addLayout(row1)

        # Row 2: Invoice Number | Date Received
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(QLabel("Invoice Number"))
        row2.addWidget(self.invoice_no, 1)
        row2.addWidget(QLabel("Date Received"))
        row2.addWidget(self.date_received, 1)
        row2.addStretch(2)
        outer.addLayout(row2)

        # PO Items header: count + running total + save-time note
        items_header = QHBoxLayout()
        self.items_count_label = QLabel("PO Items (0)")
        self.items_count_label.setObjectName("Section")
        self.total_label = QLabel("Total Amount: 0.00")
        self.total_label.setObjectName("Section")
        items_header.addWidget(self.items_count_label)
        items_header.addStretch(1)
        items_header.addWidget(self.total_label)
        outer.addLayout(items_header)

        note = QLabel(
            "Convertible consumable units like box, pack, dozen, case, and bundle "
            "will be confirmed during save."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        outer.addWidget(note)

        # Editable items grid
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_ITEM, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_SERIALS, QHeaderView.Stretch)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.verticalHeader().setDefaultSectionSize(40)
        outer.addWidget(self.table, 1)

        serial_note = QLabel(
            "Serial Number: enter up to 8 serial numbers for property items, "
            "separated by comma or new line."
        )
        serial_note.setObjectName("Muted")
        serial_note.setWordWrap(True)
        outer.addWidget(serial_note)

        # Footer
        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setObjectName("Primary")
        save.clicked.connect(self.save_incoming)
        footer.addWidget(cancel)
        footer.addWidget(save)
        outer.addLayout(footer)

    # ------------------------------------------------------------ PO lookup
    def find_purchase_order(self) -> None:
        po_no = self.po_no.text().strip()
        if not po_no:
            warn(self, "PO No is required.")
            return

        def fetch() -> dict[str, Any]:
            data = services.purchase_order(po_no)
            if not data:
                raise ApiError(404, f"PO No '{po_no}' not found.")
            return data

        def success(data: dict[str, Any]) -> None:
            self.purchase_order = data
            self.po_no.setText(data.get("poNo") or po_no)
            self.supplier_name.setText(data.get("bidderName") or "")
            self.place_of_delivery.setText(data.get("placeOfDelivery") or "")
            self.mode_of_procurement.setText(data.get("modeOfProcurement") or "")
            self.date_received.setDate(QDate.currentDate())
            self.supplier_info.setText(
                "This PO Number is linked to 1 supplier."
                if data.get("bidderName") else "This PO Number has no linked supplier."
            )
            self.items = [
                self._to_editable_item(item, index)
                for index, item in enumerate(data.get("items") or [])
            ]
            self._rebuild()

        run_action(self, fetch, success)

    def _to_editable_item(self, item: dict[str, Any], index: int) -> dict[str, Any]:
        description = (item.get("description") or "").strip()
        po_qty = to_whole_number(item.get("quantity"))
        amount = safe_float(item.get("amount"))
        po_unit_price = safe_float(item.get("price")) or (amount / po_qty if po_qty > 0 else 0)
        po_unit = (item.get("unit") or "Unit").strip() or "Unit"
        item_type = "Property" if normalize_token(item.get("type")) in PROPERTY_TYPE_TOKENS else "Consumable"
        suggested = suggest_short_item_name(description) or description
        matched = self._match_stock_number(suggested or description)
        item_name = matched.get("item_name") if matched else suggested
        category_id = matched.get("category_id") if matched else None
        record = {
            "description": description,
            "stockNo": matched.get("stock_no") if matched else "",
            "stockId": matched.get("stock_id") if matched else None,
            "itemName": item_name,
            "categoryId": category_id,
            "poQuantity": po_qty,
            "poUnit": po_unit,
            "conversionFactor": 1,
            "quantity": po_qty,
            "unit": po_unit,
            "poUnitPrice": round_money(po_unit_price),
            "unitPrice": round_money(po_unit_price),
            "itemType": item_type,
            "sourceType": item.get("type") or "",
            "serialNumbers": "",
        }
        self._recalculate(record)
        return record

    def _match_stock_number(self, name: str) -> dict[str, Any] | None:
        target = normalize_words(name)
        if not target:
            return None
        for row in self.stock_numbers:
            if normalize_words(row.get("item_name")) == target:
                return row
        tokens = [t for t in target.split(" ") if len(t) >= 4]
        for row in self.stock_numbers:
            option = normalize_words(row.get("item_name"))
            if tokens and all(t[:4] in option for t in tokens[:2]):
                return row
        return None

    def _category_name(self, category_id: int | None) -> str:
        if not category_id:
            return ""
        cat = next((c for c in self.categories if c["cat_id"] == category_id), None)
        return cat["cat_name"] if cat else ""

    # -------------------------------------------------------------- render
    def _rebuild(self) -> None:
        self._loading = True
        self.table.setRowCount(len(self.items))
        for r, item in enumerate(self.items):
            self._set_text(r, COL_ITEM, item.get("itemName"))
            self._set_stock_combo(r, item)
            self._set_category_combo(r, item)
            self._set_readonly(r, COL_PO_UNIT, item.get("poUnit") or "")
            self._set_text(r, COL_PO_QTY, str(to_whole_number(item.get("poQuantity"))))
            self._set_text(r, COL_PO_PRICE, f"{safe_float(item.get('poUnitPrice')):.2f}")
            self._set_readonly(r, COL_TOTAL, f"{safe_float(item.get('totalAmount')):,.2f}")
            self._set_type_combo(r, item)
            self._set_serial(r, item)
            self._set_remove_button(r)
        self._loading = False
        self._update_total()

    def _set_text(self, row: int, col: int, value: Any) -> None:
        cell = QTableWidgetItem("" if value is None else str(value))
        self.table.setItem(row, col, cell)

    def _set_readonly(self, row: int, col: int, value: str) -> None:
        cell = QTableWidgetItem(value)
        cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, col, cell)

    def _set_serial(self, row: int, item: dict[str, Any]) -> None:
        cell = QTableWidgetItem(item.get("serialNumbers") or "")
        cell.setToolTip("Enter up to 8 serial numbers (comma or new line). Property items only.")
        self.table.setItem(row, COL_SERIALS, cell)

    def _set_stock_combo(self, row: int, item: dict[str, Any]) -> None:
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.NoInsert)
        combo.addItem("", None)
        for stock in self.stock_numbers:
            combo.addItem(f"{stock['stock_no']} - {stock['item_name']}", stock)
        # select current
        if item.get("stockId"):
            for i in range(combo.count()):
                data = combo.itemData(i)
                if data and data.get("stock_id") == item["stockId"]:
                    combo.setCurrentIndex(i)
                    break
        combo.currentIndexChanged.connect(lambda _i, rr=row: self._on_stock_changed(rr))
        self.table.setCellWidget(row, COL_STOCK, combo)

    def _set_category_combo(self, row: int, item: dict[str, Any]) -> None:
        combo = QComboBox()
        combo.addItem("", None)
        for cat in self.categories:
            combo.addItem(cat["cat_name"], cat["cat_id"])
        if item.get("categoryId"):
            idx = combo.findData(item["categoryId"])
            if idx >= 0:
                combo.setCurrentIndex(idx)
        combo.currentIndexChanged.connect(lambda _i, rr=row: self._on_category_changed(rr))
        self.table.setCellWidget(row, COL_CATEGORY, combo)

    def _set_type_combo(self, row: int, item: dict[str, Any]) -> None:
        combo = QComboBox()
        combo.addItems(["Consumable", "Property"])
        combo.setCurrentText(item.get("itemType") or "Consumable")
        combo.currentTextChanged.connect(lambda _t, rr=row: self._on_type_changed(rr))
        self.table.setCellWidget(row, COL_TYPE, combo)

    def _set_remove_button(self, row: int) -> None:
        btn = QPushButton("Remove")
        btn.setObjectName("Danger")
        btn.clicked.connect(lambda _c, rr=row: self._remove_row(rr))
        self.table.setCellWidget(row, COL_REMOVE, btn)

    # --------------------------------------------------------------- edits
    def _on_item_changed(self, cell: QTableWidgetItem) -> None:
        if self._loading:
            return
        row, col = cell.row(), cell.column()
        if row >= len(self.items) or col not in EDITABLE_TEXT_COLS:
            return
        item = self.items[row]
        value = cell.text().strip()
        if col == COL_ITEM:
            item["itemName"] = value
        elif col == COL_PO_QTY:
            item["poQuantity"] = max(0, to_whole_number(value))
        elif col == COL_PO_PRICE:
            item["poUnitPrice"] = round_money(value)
        elif col == COL_SERIALS:
            item["serialNumbers"] = value
        self._recalculate(item)
        self._refresh_total_cell(row)
        self._update_total()

    def _on_stock_changed(self, row: int) -> None:
        if self._loading or row >= len(self.items):
            return
        combo = self.table.cellWidget(row, COL_STOCK)
        stock = combo.currentData() if combo else None
        item = self.items[row]
        if stock:
            item["stockNo"] = stock["stock_no"]
            item["stockId"] = stock.get("stock_id")
            item["itemName"] = stock.get("item_name") or item.get("itemName") or ""
            if stock.get("unit") and not item.get("unit"):
                item["unit"] = stock["unit"]
            if stock.get("category_id"):
                item["categoryId"] = stock["category_id"]
        else:
            item["stockNo"] = ""
            item["stockId"] = None
        self._loading = True
        self._set_text(row, COL_ITEM, item["itemName"])
        cat_combo = self.table.cellWidget(row, COL_CATEGORY)
        if cat_combo and item.get("categoryId"):
            idx = cat_combo.findData(item["categoryId"])
            if idx >= 0:
                cat_combo.setCurrentIndex(idx)
        self._loading = False

    def _on_category_changed(self, row: int) -> None:
        if self._loading or row >= len(self.items):
            return
        combo = self.table.cellWidget(row, COL_CATEGORY)
        self.items[row]["categoryId"] = combo.currentData() if combo else None

    def _on_type_changed(self, row: int) -> None:
        if self._loading or row >= len(self.items):
            return
        combo = self.table.cellWidget(row, COL_TYPE)
        self.items[row]["itemType"] = combo.currentText() if combo else "Consumable"
        self._recalculate(self.items[row])
        self._refresh_total_cell(row)
        self._update_total()

    def _recalculate(self, item: dict[str, Any]) -> None:
        po_qty = max(0, to_whole_number(item.get("poQuantity")))
        conversion = max(1, to_whole_number(item.get("conversionFactor"), 1))
        po_price = safe_float(item.get("poUnitPrice"))
        if (item.get("itemType") or "Consumable") == "Property":
            item["quantity"] = po_qty
            item["unitPrice"] = round_money(po_price)
        else:
            item["quantity"] = po_qty * conversion
            item["unitPrice"] = round_money(po_price / conversion if conversion else po_price)
        item["totalAmount"] = round_money(po_qty * po_price)

    def _refresh_total_cell(self, row: int) -> None:
        self._loading = True
        self._set_readonly(row, COL_TOTAL, f"{safe_float(self.items[row].get('totalAmount')):,.2f}")
        self._loading = False

    def _update_total(self) -> None:
        total = sum(safe_float(i.get("totalAmount")) for i in self.items)
        self.total_label.setText(f"Total Amount: {total:,.2f}")
        self.items_count_label.setText(f"PO Items ({len(self.items)})")

    # ------------------------------------------------------------- removal
    def _remove_row(self, row: int) -> None:
        if 0 <= row < len(self.items):
            self.items.pop(row)
            self._rebuild()

    # ---------------------------------------------------------------- save
    def _build_rows(self) -> list[dict[str, Any]] | None:
        rows: list[dict[str, Any]] = []
        used_serials: set[str] = set()
        for item in self.items:
            if to_whole_number(item.get("poQuantity")) <= 0:
                continue
            item_name = (item.get("itemName") or "").strip()
            if not item_name:
                warn(self, f"Item name is required for '{item.get('description')}'.")
                return None
            if len(item_name) > MAX_ITEM_NAME_LEN:
                warn(self, f"Item name is too long ({len(item_name)}/{MAX_ITEM_NAME_LEN}). Please rename it.")
                return None
            if not item.get("stockNo") or not item.get("stockId"):
                warn(self, f"Stock number is required for '{item_name}'.")
                return None
            serials = None
            if item.get("itemType") == "Property":
                serials = parse_serial_numbers(item.get("serialNumbers") or "")
                if len(serials) != to_whole_number(item.get("quantity")):
                    warn(self, f"Property item '{item_name}' requires {item.get('quantity')} serial number(s).")
                    return None
                if len(serials) > MAX_SERIALS:
                    warn(self, f"A property row supports up to {MAX_SERIALS} serial numbers.")
                    return None
                for serial in serials:
                    key = serial.lower()
                    if key in used_serials:
                        warn(self, f"Duplicate serial number detected: {serial}")
                        return None
                    used_serials.add(key)
            rows.append({
                "stockNo": item["stockNo"],
                "stockId": item["stockId"],
                "itemName": item_name,
                "categoryId": item.get("categoryId") or None,
                "poQty": to_whole_number(item.get("poQuantity")),
                "poUnit": item.get("poUnit") or item.get("unit") or "Unit",
                "conversionFactor": to_whole_number(item.get("conversionFactor"), 1),
                "qty": to_whole_number(item.get("quantity")),
                "unit": item.get("unit") or "Unit",
                "price": float(item.get("unitPrice") or 0),
                "poUnitPrice": float(item.get("poUnitPrice") or 0),
                "itemType": item.get("itemType") or "Consumable",
                "sourceType": item.get("sourceType") or "",
                "serialNumbers": serials,
            })
        if not rows:
            warn(self, "No incoming item rows to save.")
            return None
        return rows

    def save_incoming(self) -> None:
        if not self.purchase_order:
            warn(self, "Search and load a PO first.")
            return
        rows = self._build_rows()
        if rows is None:
            return
        po_no = self.purchase_order.get("poNo") or self.po_no.text().strip()
        payload = {
            "poNo": po_no,
            "po_no": po_no,
            "invoiceNo": self.invoice_no.text().strip() or None,
            "supplierName": self.supplier_name.text().strip() or None,
            "dateReceived": self.date_received.date().toString("yyyy-MM-dd"),
            "rows": rows,
        }

        def success(data: dict[str, Any]) -> None:
            supplies = data.get("suppliesCreatedCount") or 0
            properties = data.get("propertiesCreatedCount") or 0
            info(self, f"Saved incoming items.\nSupplies: {supplies}\nProperty: {properties}")
            self.saved.emit()
            self.accept()

        run_action(self, lambda: services.create_supply_batch(payload, self.user["user_id"]), success)
