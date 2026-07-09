from __future__ import annotations

from typing import Any

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateEdit,
    QDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.core.errors import ApiError
from app.ui.utils import (
    CONVERTIBLE_CONSUMABLE_UNITS,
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

# Summary grid columns. Full details are edited in the per-row modal.
COL_ITEM = 0
COL_PO_UNIT = 1
COL_PO_QTY = 2
COL_QTY_RECEIVED = 3
COL_TOTAL = 4
COL_REMOVE = 5

HEADERS = ["Item Name", "PO Unit", "PO Qty", "Qty Received", "Total Amount", "Action"]

MAX_ITEM_NAME_LEN = 50


class IncomingItemDialog(QDialog):
    """Configure all details of a single incoming PO line item."""

    def __init__(
        self,
        parent,
        item: dict[str, Any],
        stock_numbers: list[dict[str, Any]],
        categories: list[dict[str, Any]],
    ):
        super().__init__(parent)
        self.item = item
        self.stock_numbers = stock_numbers
        self.categories = categories
        self.setWindowTitle("Configure Item")
        self.setModal(True)
        self.setMinimumWidth(820)
        self.resize(900, 480)

        # Component template = the part names defined once for the whole set.
        # Each part carries a stable id so serials survive renames.
        self._next_part_id = 1
        self._template: list[dict[str, Any]] = []
        for name in (item.get("componentTemplate") or []):
            self._template.append({"id": self._next_part_id, "name": name})
            self._next_part_id += 1
        if not self._template:
            first = (item.get("sets") or [{}])[0]
            for comp in (first.get("components") or []):
                self._template.append({"id": self._next_part_id, "name": comp.get("name", "")})
                self._next_part_id += 1

        # Per-unit data: serial of the unit + serials keyed by part id.
        name_to_id = {t["name"]: t["id"] for t in self._template}
        self._sets: list[dict[str, Any]] = []
        for s in (item.get("sets") or []):
            parts: dict[int, str] = {}
            for comp in (s.get("components") or []):
                pid = name_to_id.get(comp.get("name"))
                if pid is not None:
                    parts[pid] = comp.get("serial", "")
            self._sets.append({"serial": s.get("serial", ""), "parts": parts})

        # Widget references for reading values back.
        self._template_edits: list[QLineEdit] = []
        self._desktop_serial_edits: list[QLineEdit] = []
        self._unit_widgets: list[dict[str, Any]] = []

        self._build()
        self._update_total()
        self._update_conversion()
        self._sync_sections()

    # --------------------------------------------------------------- build
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(10)

        # --- Widgets ---
        self.item_name = QLineEdit(self.item.get("itemName") or "")
        self.item_name.setMaxLength(MAX_ITEM_NAME_LEN)

        self.description = QLineEdit(self.item.get("description") or "")
        self.description.setReadOnly(True)

        self.stock_combo = QComboBox()
        self.stock_combo.setEditable(True)
        self.stock_combo.setInsertPolicy(QComboBox.NoInsert)
        # Keep the field narrow despite long item names; the popup stays readable.
        self.stock_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.stock_combo.setMinimumContentsLength(6)
        self.stock_combo.view().setMinimumWidth(360)
        self.stock_combo.addItem("", None)
        for stock in self.stock_numbers:
            self.stock_combo.addItem(f"{stock['stock_no']} - {stock['item_name']}", stock)
        # Filter the popup to entries containing the typed words (not prefix-only).
        completer = self.stock_combo.completer()
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        if self.item.get("stockId"):
            for i in range(self.stock_combo.count()):
                data = self.stock_combo.itemData(i)
                if data and data.get("stock_id") == self.item["stockId"]:
                    self.stock_combo.setCurrentIndex(i)
                    break
        self.stock_combo.currentIndexChanged.connect(self._on_stock_changed)

        self.category_combo = QComboBox()
        self.category_combo.addItem("", None)
        for cat in self.categories:
            self.category_combo.addItem(cat["cat_name"], cat["cat_id"])
        if self.item.get("categoryId"):
            idx = self.category_combo.findData(self.item["categoryId"])
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)

        self.po_unit = QLineEdit(self.item.get("poUnit") or "")
        self.po_unit.setReadOnly(True)
        self.po_unit.setMaximumWidth(160)

        self.po_qty = QLineEdit(str(to_whole_number(self.item.get("poQuantity"))))
        self.po_qty.textChanged.connect(self._on_qty_changed)
        self.po_qty.setMaximumWidth(160)

        self.po_price = QLineEdit(f"{safe_float(self.item.get('poUnitPrice')):.2f}")
        self.po_price.textChanged.connect(self._update_total)
        self.po_price.textChanged.connect(self._update_conversion)
        self.po_price.setMaximumWidth(160)

        self.type_combo = QComboBox()
        self.type_combo.addItems(["Consumable", "Property"])
        self.type_combo.setCurrentText(self.item.get("itemType") or "Consumable")
        self.type_combo.currentTextChanged.connect(self._on_type_changed)

        self.total_value = QLabel("0.00")
        self.total_value.setObjectName("Section")

        # Consumable-only: convert the PO unit (box/pack/...) into receiving pieces.
        self.conv_factor = QLineEdit(str(max(1, to_whole_number(self.item.get("conversionFactor"), 1))))
        self.conv_factor.setMaximumWidth(160)
        self.conv_factor.textChanged.connect(self._update_conversion)
        self.recv_unit = QLineEdit(self.item.get("unit") or self.item.get("poUnit") or "")
        self.recv_unit.setMaximumWidth(160)
        self.recv_unit.textChanged.connect(self._update_conversion)
        self.qty_received_value = QLabel("0")
        self.qty_received_value.setObjectName("Section")
        self.recv_price_value = QLabel("0.00")
        self.recv_price_value.setObjectName("Section")

        # --- Grid layout (three label+field column pairs) ---
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        form.setColumnStretch(5, 1)

        # Row 0: Item Name (wide) | Stock Number
        form.addWidget(QLabel("Item Name"), 0, 0)
        form.addWidget(self.item_name, 0, 1, 1, 3)
        form.addWidget(QLabel("Stock Number"), 0, 4)
        form.addWidget(self.stock_combo, 0, 5)

        # Row 1: Description (wide) | Category
        form.addWidget(QLabel("Description"), 1, 0)
        form.addWidget(self.description, 1, 1, 1, 3)
        form.addWidget(QLabel("Category"), 1, 4)
        form.addWidget(self.category_combo, 1, 5)

        # Row 2: PO Unit | PO Qty | Item Type
        form.addWidget(QLabel("PO Unit"), 2, 0)
        form.addWidget(self.po_unit, 2, 1)
        form.addWidget(QLabel("PO Qty"), 2, 2)
        form.addWidget(self.po_qty, 2, 3)
        form.addWidget(QLabel("Item Type"), 2, 4)
        form.addWidget(self.type_combo, 2, 5)

        # Row 3: PO Unit Price | Total Amount
        form.addWidget(QLabel("PO Unit Price"), 3, 0)
        form.addWidget(self.po_price, 3, 1)
        form.addWidget(QLabel("Total Amount"), 3, 2)
        form.addWidget(self.total_value, 3, 3)

        outer.addLayout(form)

        # ---- Consumable-only section: unit conversion ----
        self.conversion_box = QGroupBox("Receiving Details")
        conv = QGridLayout(self.conversion_box)
        conv.setHorizontalSpacing(12)
        conv.setVerticalSpacing(8)
        conv.addWidget(QLabel("Conversion Factor"), 0, 0)
        conv.addWidget(self.conv_factor, 0, 1)
        conv.addWidget(QLabel("Received Unit"), 0, 2)
        conv.addWidget(self.recv_unit, 0, 3)
        conv.addWidget(QLabel("Qty Received"), 0, 4)
        conv.addWidget(self.qty_received_value, 0, 5)
        conv.addWidget(QLabel("Unit Price (received)"), 1, 0)
        conv.addWidget(self.recv_price_value, 1, 1)
        conv.setColumnStretch(6, 1)
        self.conv_hint = QLabel("")
        self.conv_hint.setObjectName("Muted")
        self.conv_hint.setWordWrap(True)
        conv.addWidget(self.conv_hint, 2, 0, 1, 7)
        outer.addWidget(self.conversion_box)

        # ---- Property-only section: serials or set components ----
        self.property_box = QGroupBox("Property Details")
        prop_layout = QVBoxLayout(self.property_box)
        prop_layout.setSpacing(8)

        self.set_check = QCheckBox("This item is a set (e.g. Desktop with components)")
        self.set_check.setChecked(bool(self.item.get("isSet")))
        self.set_check.toggled.connect(self._on_set_toggled)
        prop_layout.addWidget(self.set_check)

        # Plain serials (one per unit)
        self.serial_group = QWidget()
        serial_layout = QVBoxLayout(self.serial_group)
        serial_layout.setContentsMargins(0, 0, 0, 0)
        serial_layout.setSpacing(4)
        serial_layout.addWidget(QLabel("Serial Number"))
        self.serials = QPlainTextEdit(self.item.get("serialNumbers") or "")
        self.serials.setFixedHeight(72)
        serial_layout.addWidget(self.serials)
        self.serial_hint = QLabel("")
        self.serial_hint.setObjectName("Muted")
        self.serial_hint.setWordWrap(True)
        serial_layout.addWidget(self.serial_hint)
        prop_layout.addWidget(self.serial_group)

        # Sets editor: a 2-step wizard.
        #   Step 1 - enter each unit's serial and define the component parts.
        #   Step 2 - enter the serial of each component, per unit.
        self.sets_group = QWidget()
        sets_layout = QVBoxLayout(self.sets_group)
        sets_layout.setContentsMargins(0, 0, 0, 0)
        sets_layout.setSpacing(6)

        self.step_label = QLabel("")
        self.step_label.setObjectName("Section")
        sets_layout.addWidget(self.step_label)

        self.set_stack = QStackedWidget()

        # --- Step 1 page: unit serials + component parts ---
        step1 = QWidget()
        step1_layout = QVBoxLayout(step1)
        step1_layout.setContentsMargins(0, 0, 0, 0)
        step1_layout.setSpacing(6)
        step1_layout.addWidget(QLabel("Unit serial numbers"))
        self.desktops_scroll = QScrollArea()
        self.desktops_scroll.setWidgetResizable(True)
        self.desktops_scroll.setMinimumHeight(150)
        self.desktops_host = QWidget()
        self.desktops_layout = QVBoxLayout(self.desktops_host)
        self.desktops_layout.setContentsMargins(0, 0, 0, 0)
        self.desktops_layout.setSpacing(4)
        self.desktops_scroll.setWidget(self.desktops_host)
        step1_layout.addWidget(self.desktops_scroll)
        step1_layout.addWidget(QLabel("Components on each unit"))
        self.template_host = QWidget()
        self.template_layout = QVBoxLayout(self.template_host)
        self.template_layout.setContentsMargins(0, 0, 0, 0)
        self.template_layout.setSpacing(4)
        step1_layout.addWidget(self.template_host)
        add_part = QPushButton("+ Add component")
        add_part.clicked.connect(self._add_template_part)
        step1_layout.addWidget(add_part, alignment=Qt.AlignLeft)
        self.set_stack.addWidget(step1)

        # --- Step 2 page: component serials per unit ---
        step2 = QWidget()
        step2_layout = QVBoxLayout(step2)
        step2_layout.setContentsMargins(0, 0, 0, 0)
        step2_layout.setSpacing(6)
        self.units_scroll = QScrollArea()
        self.units_scroll.setWidgetResizable(True)
        self.units_scroll.setMinimumHeight(300)
        self.units_host = QWidget()
        self.units_layout = QVBoxLayout(self.units_host)
        self.units_layout.setContentsMargins(0, 0, 0, 0)
        self.units_layout.setSpacing(8)
        self.units_scroll.setWidget(self.units_host)
        step2_layout.addWidget(self.units_scroll)
        self.set_stack.addWidget(step2)

        sets_layout.addWidget(self.set_stack)

        sets_hint = QLabel(
            "Each unit becomes a parent property record (with its own serial); its "
            "components become child records bound to that unit."
        )
        sets_hint.setObjectName("Muted")
        sets_hint.setWordWrap(True)
        sets_layout.addWidget(sets_hint)
        prop_layout.addWidget(self.sets_group)

        outer.addWidget(self.property_box)
        outer.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.clicked.connect(self.reject)
        self.back_btn = QPushButton("← Back")
        self.back_btn.setAutoDefault(False)
        self.back_btn.clicked.connect(self._go_back)
        self.next_btn = QPushButton("Next →")
        self.next_btn.setObjectName("Primary")
        self.next_btn.clicked.connect(self._go_next)
        self.done_btn = QPushButton("Done")
        self.done_btn.setObjectName("Primary")
        self.done_btn.clicked.connect(self.accept)
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.back_btn)
        footer.addWidget(self.next_btn)
        footer.addWidget(self.done_btn)
        outer.addLayout(footer)

    # ------------------------------------------------------------------ sets
    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            child = layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()

    def _sync_sets_count(self) -> None:
        """Grow/shrink the working units list so it matches the PO quantity."""
        qty = max(0, to_whole_number(self.po_qty.text()))
        while len(self._sets) < qty:
            self._sets.append({"serial": "", "parts": {}})
        while len(self._sets) > qty:
            self._sets.pop()

    # ---- component template (the part names, defined once) ----
    def _read_template_from_ui(self) -> None:
        for part, edit in zip(self._template, self._template_edits):
            part["name"] = edit.text().strip()

    def _rebuild_template_ui(self) -> None:
        self._clear_layout(self.template_layout)
        self._template_edits = []
        for part in self._template:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            edit = QLineEdit(part.get("name", ""))
            edit.setPlaceholderText("Component name (e.g. Monitor)")
            edit.editingFinished.connect(self._on_template_renamed)
            row_layout.addWidget(edit, 1)
            remove = QPushButton()
            remove.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
            remove.setObjectName("Danger")
            remove.setToolTip("Remove part")
            remove.setCursor(Qt.PointingHandCursor)
            remove.setFixedWidth(36)
            remove.clicked.connect(lambda _c, pid=part["id"]: self._remove_template_part(pid))
            row_layout.addWidget(remove)
            self.template_layout.addWidget(row)
            self._template_edits.append(edit)

    def _add_template_part(self) -> None:
        self._read_template_from_ui()
        self._template.append({"id": self._next_part_id, "name": ""})
        self._next_part_id += 1
        self._rebuild_template_ui()

    def _remove_template_part(self, part_id: int) -> None:
        self._read_template_from_ui()
        self._template = [p for p in self._template if p["id"] != part_id]
        for unit in self._sets:
            unit.get("parts", {}).pop(part_id, None)
        self._rebuild_template_ui()

    def _on_template_renamed(self) -> None:
        self._read_template_from_ui()

    # ---- step 1: unit serials ----
    def _read_desktops_from_ui(self) -> None:
        for idx, edit in enumerate(self._desktop_serial_edits):
            if idx < len(self._sets):
                self._sets[idx]["serial"] = edit.text().strip()

    def _rebuild_desktops_ui(self) -> None:
        self._clear_layout(self.desktops_layout)
        self._desktop_serial_edits = []
        unit_label = self.item_name.text().strip() or "Unit"
        for index, unit in enumerate(self._sets, start=1):
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            label = QLabel(f"{unit_label} {index}")
            label.setMinimumWidth(120)
            row_layout.addWidget(label)
            edit = QLineEdit(unit.get("serial", ""))
            edit.setPlaceholderText("Serial number")
            row_layout.addWidget(edit, 1)
            self.desktops_layout.addWidget(row)
            self._desktop_serial_edits.append(edit)
        self.desktops_layout.addStretch(1)

    # ---- step 2: component serials per unit ----
    def _read_units_from_ui(self) -> None:
        for idx, widgets in enumerate(self._unit_widgets):
            if idx >= len(self._sets):
                break
            parts = self._sets[idx].setdefault("parts", {})
            for part_id, edit in widgets["parts"].items():
                parts[part_id] = edit.text().strip()

    def _rebuild_units_ui(self) -> None:
        self._clear_layout(self.units_layout)
        self._unit_widgets = []
        unit_label = self.item_name.text().strip() or "Unit"
        for index, unit in enumerate(self._sets, start=1):
            serial = unit.get("serial", "") or "(no serial)"
            box = QGroupBox(f"{unit_label} {index}  —  {serial}")
            form = QFormLayout(box)
            form.setSpacing(6)
            part_edits: dict[int, QLineEdit] = {}
            for part in self._template:
                edit = QLineEdit(unit.get("parts", {}).get(part["id"], ""))
                label = part.get("name") or "Component"
                edit.setPlaceholderText(f"{label} serial number")
                form.addRow(f"{label} Serial", edit)
                part_edits[part["id"]] = edit
            if not self._template:
                empty = QLabel("No components defined. Go back and add components.")
                empty.setObjectName("Muted")
                form.addRow(empty)
            self.units_layout.addWidget(box)
            self._unit_widgets.append({"parts": part_edits})
        self.units_layout.addStretch(1)

    # ---- wizard navigation ----
    def _go_next(self) -> None:
        self._read_desktops_from_ui()
        self._read_template_from_ui()
        if not self._validate_step1():
            return
        self._rebuild_units_ui()
        self.set_stack.setCurrentIndex(1)
        self._update_step_ui()
        self._fit_height()

    def _go_back(self) -> None:
        self._read_units_from_ui()
        self.set_stack.setCurrentIndex(0)
        self._update_step_ui()
        self._fit_height()

    def _fit_height(self) -> None:
        """Resize to the content height so the dialog isn't left with empty space."""
        self.resize(self.width(), self.sizeHint().height())

    def _validate_step1(self) -> bool:
        qty = max(0, to_whole_number(self.po_qty.text()))
        if qty <= 0:
            warn(self, "Enter a PO Qty greater than zero first.")
            return False
        unit_label = self.item_name.text().strip() or "unit"
        seen: set[str] = set()
        for index, unit in enumerate(self._sets, start=1):
            serial = (unit.get("serial") or "").strip()
            if not serial:
                warn(self, f"Enter the serial number for {unit_label} {index}.")
                return False
            key = serial.lower()
            if key in seen:
                warn(self, f"Duplicate unit serial number: {serial}")
                return False
            seen.add(key)
        if not [p for p in self._template if p["name"].strip()]:
            warn(self, "Add at least one component.")
            return False
        return True

    def _update_step_ui(self) -> None:
        is_set = self.type_combo.currentText() == "Property" and self.set_check.isChecked()
        if not is_set:
            self.step_label.setText("")
            self.back_btn.setVisible(False)
            self.next_btn.setVisible(False)
            self.done_btn.setVisible(True)
            self.done_btn.setText("Done")
            self.done_btn.setDefault(True)
            return
        if self.set_stack.currentIndex() == 0:
            self.step_label.setText("Step 1 of 2 — Unit serials & components")
            self.back_btn.setVisible(False)
            self.next_btn.setVisible(True)
            self.next_btn.setDefault(True)
            self.done_btn.setVisible(False)
        else:
            self.step_label.setText("Step 2 of 2 — Component serials")
            self.back_btn.setVisible(True)
            self.next_btn.setVisible(False)
            self.done_btn.setVisible(True)
            self.done_btn.setText("Save")
            self.done_btn.setDefault(True)

    # --------------------------------------------------------------- events
    def _on_stock_changed(self) -> None:
        stock = self.stock_combo.currentData()
        if not stock:
            return
        if stock.get("item_name"):
            self.item_name.setText(stock["item_name"])
        if stock.get("category_id"):
            idx = self.category_combo.findData(stock["category_id"])
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)

    def _on_type_changed(self, _text: str) -> None:
        self._sync_sections()
        self._update_total()

    def _on_set_toggled(self, _checked: bool) -> None:
        self._sync_sections()

    def _on_qty_changed(self, _text: str) -> None:
        self._update_total()
        self._update_conversion()
        if self.type_combo.currentText() == "Property" and self.set_check.isChecked():
            if self.set_stack.currentIndex() == 0:
                self._read_desktops_from_ui()
            else:
                self._read_units_from_ui()
            self._sync_sets_count()
            self._rebuild_desktops_ui()
            if self.set_stack.currentIndex() == 1:
                self._rebuild_units_ui()
        else:
            self._update_serial_hint()

    def _sync_sections(self) -> None:
        is_property = self.type_combo.currentText() == "Property"
        self.conversion_box.setVisible(not is_property)
        if not is_property:
            self._update_conversion()
        self.property_box.setVisible(is_property)
        if is_property:
            is_set = self.set_check.isChecked()
            self.serial_group.setVisible(not is_set)
            self.sets_group.setVisible(is_set)
            if is_set:
                self._sync_sets_count()
                self.set_stack.setCurrentIndex(0)
                self._rebuild_desktops_ui()
                self._rebuild_template_ui()
            else:
                self._update_serial_hint()
        self._update_step_ui()
        self._fit_height()

    def _update_serial_hint(self) -> None:
        qty = max(0, to_whole_number(self.po_qty.text()))
        self.serial_hint.setText(
            f"Enter exactly {qty} serial number(s) (one per unit), "
            "separated by comma or new line."
        )

    def _update_total(self) -> None:
        po_qty = max(0, to_whole_number(self.po_qty.text()))
        po_price = safe_float(self.po_price.text())
        self.total_value.setText(f"{round_money(po_qty * po_price):,.2f}")

    def _update_conversion(self) -> None:
        qty = max(0, to_whole_number(self.po_qty.text()))
        factor = max(1, to_whole_number(self.conv_factor.text(), 1))
        price = safe_float(self.po_price.text())
        unit = self.recv_unit.text().strip() or self.po_unit.text().strip()
        self.qty_received_value.setText(f"{qty * factor:,} {unit}".strip())
        self.recv_price_value.setText(f"{round_money(price / factor):,.2f}")
        po_unit = self.po_unit.text().strip()
        if normalize_token(po_unit) in CONVERTIBLE_CONSUMABLE_UNITS:
            self.conv_hint.setText(
                f"The PO unit is '{po_unit}' — set the Conversion Factor to how many "
                f"pieces each {po_unit.lower()} contains and enter the received unit (e.g. pcs)."
            )
        else:
            self.conv_hint.setText(
                "Leave the Conversion Factor at 1 when the item is received in the same unit as ordered."
            )

    # --------------------------------------------------------------- accept
    def accept(self) -> None:
        name = self.item_name.text().strip()
        if not name:
            warn(self, "Item name is required.")
            return
        if len(name) > MAX_ITEM_NAME_LEN:
            warn(self, f"Item name is too long ({len(name)}/{MAX_ITEM_NAME_LEN}). Please rename it.")
            return

        is_property = self.type_combo.currentText() == "Property"
        is_set = is_property and self.set_check.isChecked()

        if is_property:
            self.item["conversionFactor"] = 1
            self.item["unit"] = self.item.get("poUnit") or "Unit"
        else:
            factor = to_whole_number(self.conv_factor.text(), 0)
            if factor <= 0:
                warn(self, "Conversion Factor must be a whole number of at least 1.")
                return
            self.item["conversionFactor"] = factor
            self.item["unit"] = self.recv_unit.text().strip() or self.item.get("poUnit") or "Unit"

        stock = self.stock_combo.currentData()
        self.item["itemName"] = name
        if stock:
            self.item["stockNo"] = stock["stock_no"]
            self.item["stockId"] = stock.get("stock_id")
        else:
            self.item["stockNo"] = ""
            self.item["stockId"] = None
        self.item["categoryId"] = self.category_combo.currentData()
        self.item["poQuantity"] = max(0, to_whole_number(self.po_qty.text()))
        self.item["poUnitPrice"] = round_money(self.po_price.text())
        self.item["itemType"] = self.type_combo.currentText()
        self.item["isSet"] = is_set
        if is_set:
            self._read_desktops_from_ui()
            self._read_template_from_ui()
            self._read_units_from_ui()
            self._sync_sets_count()
            self.item["componentTemplate"] = [p["name"] for p in self._template]
            sets_out: list[dict[str, Any]] = []
            for unit in self._sets:
                components = [
                    {"name": p["name"], "serial": unit.get("parts", {}).get(p["id"], "")}
                    for p in self._template
                ]
                sets_out.append({"serial": unit.get("serial", ""), "components": components})
            self.item["sets"] = sets_out
        else:
            self.item["sets"] = []
        self.item["serialNumbers"] = (
            self.serials.toPlainText().strip() if (is_property and not is_set) else ""
        )
        super().accept()


class IncomingDialog(QDialog):
    """Find a PO, review/adjust its line items, then post them to inventory."""

    saved = Signal()

    def __init__(self, parent, user: dict[str, Any]):
        super().__init__(parent)
        self.user = user
        self.setWindowTitle("Add Incoming Supply")
        self.resize(980, 700)
        self.setModal(True)

        self.purchase_order: dict[str, Any] | None = None
        self.items: list[dict[str, Any]] = []
        self._loading = False
        self._suppliers: list[str] = []
        self._loading_suppliers = False

        # Lookups for the per-row editor.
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

        # PO details. The supplier is a combo because one PO No can be split
        # across several suppliers; picking one reloads that supplier's items.
        self.supplier_combo = QComboBox()
        self.supplier_combo.setEnabled(False)
        self.supplier_combo.currentTextChanged.connect(self._on_supplier_changed)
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
        row1.addWidget(self.supplier_combo, 2)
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
            "Click a row to configure its stock number, category, unit price, "
            "item type, and serial numbers."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        outer.addWidget(note)

        # Summary items grid (full editing happens in the per-row modal)
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_ITEM, QHeaderView.Stretch)
        header.setSectionResizeMode(COL_PO_UNIT, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_PO_QTY, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_QTY_RECEIVED, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_TOTAL, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_REMOVE, QHeaderView.ResizeToContents)
        self.table.cellClicked.connect(self._on_cell_clicked)
        self.table.verticalHeader().setDefaultSectionSize(40)
        outer.addWidget(self.table, 1)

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

        def fetch() -> tuple[list[str], dict[str, Any]]:
            suppliers = services.po_suppliers(po_no)
            selected = suppliers[0] if len(suppliers) > 1 else None
            data = services.purchase_order(po_no, selected)
            if not data:
                raise ApiError(404, f"PO No '{po_no}' not found.")
            return suppliers, data

        def success(result: tuple[list[str], dict[str, Any]]) -> None:
            suppliers, data = result
            self._suppliers = suppliers
            self._loading_suppliers = True
            self.supplier_combo.clear()
            names = suppliers or ([data.get("bidderName")] if data.get("bidderName") else [])
            self.supplier_combo.addItems(names)
            self.supplier_combo.setEnabled(len(names) > 1)
            self._loading_suppliers = False
            if len(names) > 1:
                self.supplier_info.setText(
                    f"This PO Number is linked to {len(names)} suppliers — "
                    "select the supplier of this delivery. Switching reloads the items."
                )
            elif names:
                self.supplier_info.setText("This PO Number is linked to 1 supplier.")
            else:
                self.supplier_info.setText("This PO Number has no linked supplier.")
            self._apply_purchase_order(data)

        run_action(self, fetch, success)

    def _on_supplier_changed(self, supplier: str) -> None:
        if self._loading_suppliers or len(self._suppliers) < 2 or not supplier:
            return
        po_no = self.po_no.text().strip()

        def fetch() -> dict[str, Any]:
            data = services.purchase_order(po_no, supplier)
            if not data:
                raise ApiError(404, f"PO No '{po_no}' has no items for supplier '{supplier}'.")
            return data

        run_action(self, fetch, self._apply_purchase_order)

    def _apply_purchase_order(self, data: dict[str, Any]) -> None:
        self.purchase_order = data
        self.po_no.setText(data.get("poNo") or self.po_no.text().strip())
        self.place_of_delivery.setText(data.get("placeOfDelivery") or "")
        self.mode_of_procurement.setText(data.get("modeOfProcurement") or "")
        self.date_received.setDate(QDate.currentDate())
        self.items = [
            self._to_editable_item(item, index)
            for index, item in enumerate(data.get("items") or [])
        ]
        self._rebuild()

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
            "isSet": False,
            "componentTemplate": [],
            "sets": [],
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
            self._set_readonly(r, COL_ITEM, item.get("itemName") or "")
            self._set_readonly(r, COL_PO_UNIT, item.get("poUnit") or "", Qt.AlignCenter)
            self._set_readonly(r, COL_PO_QTY, str(to_whole_number(item.get("poQuantity"))), Qt.AlignRight | Qt.AlignVCenter)
            received = f"{to_whole_number(item.get('quantity'))} {item.get('unit') or ''}".strip()
            self._set_readonly(r, COL_QTY_RECEIVED, received, Qt.AlignRight | Qt.AlignVCenter)
            self._set_readonly(r, COL_TOTAL, f"{safe_float(item.get('totalAmount')):,.2f}", Qt.AlignRight | Qt.AlignVCenter)
            self._set_remove_button(r)
        self._loading = False
        self._update_total()

    def _set_readonly(self, row: int, col: int, value: str, alignment: Qt.Alignment | None = None) -> None:
        cell = QTableWidgetItem(value)
        cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
        if alignment is not None:
            cell.setTextAlignment(alignment)
        self.table.setItem(row, col, cell)

    def _set_remove_button(self, row: int) -> None:
        btn = QPushButton()
        btn.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        btn.setObjectName("Danger")
        btn.setToolTip("Remove item")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedWidth(40)
        btn.clicked.connect(lambda _c, rr=row: self._remove_row(rr))
        wrap = QWidget()
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(btn, alignment=Qt.AlignCenter)
        self.table.setCellWidget(row, COL_REMOVE, wrap)

    # ----------------------------------------------------------- row editor
    def _on_cell_clicked(self, row: int, col: int) -> None:
        if self._loading or col == COL_REMOVE:
            return
        if not (0 <= row < len(self.items)):
            return
        item = self.items[row]
        dialog = IncomingItemDialog(self, item, self.stock_numbers, self.categories)
        if dialog.exec() == QDialog.Accepted:
            self._recalculate(item)
            self._rebuild()
            self.table.selectRow(row)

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
    def _claim_serial(self, serial: str, used_serials: set[str]) -> bool:
        key = serial.lower()
        if key in used_serials:
            warn(self, f"Duplicate serial number detected: {serial}")
            return False
        used_serials.add(key)
        return True

    def _build_sets_payload(
        self, item: dict[str, Any], item_name: str, used_serials: set[str]
    ) -> list[dict[str, Any]] | None:
        """Turn the UI sets (per-unit serial + components) into the backend payload."""
        sets = item.get("sets") or []
        po_qty = to_whole_number(item.get("poQuantity"))
        if len(sets) != po_qty:
            warn(self, f"Set item '{item_name}' must have exactly {po_qty} configured set(s).")
            return None
        payload: list[dict[str, Any]] = []
        for index, st in enumerate(sets, start=1):
            set_serial = (st.get("serial") or "").strip()
            if not set_serial:
                warn(self, f"Set {index} of '{item_name}' needs a serial number.")
                return None
            if not self._claim_serial(set_serial, used_serials):
                return None
            components = st.get("components") or []
            if not components:
                warn(self, f"Set {index} of '{item_name}' needs at least one component.")
                return None
            comp_payload: list[dict[str, Any]] = []
            for comp in components:
                name = (comp.get("name") or "").strip()
                if not name:
                    warn(self, f"A component of set {index} ('{item_name}') needs a name.")
                    return None
                serial = (comp.get("serial") or "").strip() or None
                if serial and not self._claim_serial(serial, used_serials):
                    return None
                comp_payload.append({"name": name, "serialNo": serial})
            payload.append({"setNo": index, "serialNo": set_serial, "components": comp_payload})
        return payload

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
            serials: list[str] | None = None
            sets_payload: list[dict[str, Any]] | None = None
            is_property = item.get("itemType") == "Property"
            if is_property and item.get("isSet"):
                sets_payload = self._build_sets_payload(item, item_name, used_serials)
                if sets_payload is None:
                    return None
            elif is_property:
                serials = parse_serial_numbers(item.get("serialNumbers") or "")
                if len(serials) != to_whole_number(item.get("quantity")):
                    warn(self, f"Property item '{item_name}' requires {item.get('quantity')} serial number(s).")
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
                "sets": sets_payload,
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
            "supplierName": self.supplier_combo.currentText().strip() or None,
            "supplierId": self.purchase_order.get("supplierId"),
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
