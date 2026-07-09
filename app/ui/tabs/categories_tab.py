from __future__ import annotations

from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui.utils import info, run_action, warn
from app.ui.widgets.data_table import DataTable


class CategoriesTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        forms = QHBoxLayout()
        forms.addWidget(self._build_category_form())
        forms.addWidget(self._build_stock_form())
        outer.addLayout(forms)

        self.table = DataTable([
            ("cat_code", "Category Code", 160),
            ("cat_name", "Category Name", 260),
            ("tooltip", "Tooltip", 0),
        ])
        self.table.set_empty_message("No categories found.")
        outer.addWidget(self.table)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        outer.addWidget(refresh)

        self.refresh()

    def _build_category_form(self) -> QGroupBox:
        box = QGroupBox("Add Category")
        form = QFormLayout(box)
        self.cat_code = QLineEdit()
        self.cat_name = QLineEdit()
        self.tooltip = QLineEdit()
        form.addRow("Code", self.cat_code)
        form.addRow("Name", self.cat_name)
        form.addRow("Tooltip", self.tooltip)
        save = QPushButton("Save Category")
        save.setObjectName("Primary")
        save.clicked.connect(self.save_category)
        form.addRow(save)
        return box

    def _build_stock_form(self) -> QGroupBox:
        box = QGroupBox("Add Stock Number")
        form = QFormLayout(box)
        self.stock_no = QLineEdit()
        self.stock_item = QLineEdit()
        self.stock_unit = QLineEdit()
        form.addRow("Stock No", self.stock_no)
        form.addRow("Item Name", self.stock_item)
        form.addRow("Unit", self.stock_unit)
        save = QPushButton("Save Stock No")
        save.setObjectName("Primary")
        save.clicked.connect(self.save_stock)
        form.addRow(save)
        return box

    def refresh(self) -> None:
        run_action(self, services.categories, self.table.set_rows)

    def save_category(self) -> None:
        data = {
            "catCode": self.cat_code.text().strip(),
            "catName": self.cat_name.text().strip(),
            "tooltip": self.tooltip.text().strip() or None,
        }
        if not data["catCode"] or not data["catName"]:
            warn(self, "Category code and name are required.")
            return

        def success(_data) -> None:
            self.cat_code.clear()
            self.cat_name.clear()
            self.tooltip.clear()
            self.refresh()

        run_action(self, lambda: services.create_category(data), success)

    def save_stock(self) -> None:
        data = {
            "stockNo": self.stock_no.text().strip(),
            "itemName": self.stock_item.text().strip(),
            "unit": self.stock_unit.text().strip() or None,
        }
        if not data["stockNo"] or not data["itemName"]:
            warn(self, "Stock number and item name are required.")
            return

        def success(_data) -> None:
            self.stock_no.clear()
            self.stock_item.clear()
            self.stock_unit.clear()
            info(self, "Stock number saved.")

        run_action(self, lambda: services.create_stock_number(data), success)
