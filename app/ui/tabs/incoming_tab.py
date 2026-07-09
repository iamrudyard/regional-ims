from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui.dialogs.incoming_dialog import IncomingDialog
from app.ui.dialogs.incoming_log_dialogs import EditIncomingLogDialog, ReceiveHistoryDialog
from app.ui.utils import confirm, run_action, safe_float

HEADERS = [
    "PO No / Item", "Supplier", "Date Received", "Type",
    "Qty", "Unit", "Unit Price", "Amount", "Received By", "Action",
]
COL_ACTION = len(HEADERS) - 1
ROW_HEIGHT = 40


def _date_only(value: Any) -> str:
    return str(value or "")[:10]


def _money(value: Any) -> str:
    return f"{safe_float(value):,.2f}"


class IncomingTab(QWidget):
    """Deliveries grouped by PO No (newest first); expand a PO to see its items."""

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
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search PO No, item, supplier…  (Enter)")
        self.search.setMaximumWidth(280)
        self.search.returnPressed.connect(self.refresh)
        toolbar.addWidget(self.search)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(refresh)
        add = QPushButton("Add Incoming")
        add.setObjectName("Primary")
        add.clicked.connect(self.open_add_incoming)
        toolbar.addWidget(add)
        outer.addLayout(toolbar)

        hint = QLabel(
            "Expand a PO to see its items. Use the item's actions to view its "
            "receive history, edit, or delete the record."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        outer.addWidget(hint)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(HEADERS))
        self.tree.setHeaderLabels(HEADERS)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionBehavior(QTreeWidget.SelectRows)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, COL_ACTION):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COL_ACTION, QHeaderView.Fixed)
        header.resizeSection(COL_ACTION, 124)
        self.tree.itemDoubleClicked.connect(self._on_double_clicked)
        outer.addWidget(self.tree, 1)

        self.refresh()

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        term = self.search.text().strip() or None
        run_action(self, lambda: services.supply_logs(None, None, term), self._populate)

    def _populate(self, rows: list[dict[str, Any]]) -> None:
        self.tree.clear()
        # Rows arrive newest first; group them per PO + supplier, keeping order.
        groups: dict[Any, dict[str, Any]] = {}
        for row in rows:
            key = row.get("po_id") or ("log", row.get("log_id"))
            group = groups.get(key)
            if group is None:
                group = {"po_no": row.get("po_no"), "supplier": row.get("supplier_name"), "rows": []}
                groups[key] = group
            group["rows"].append(row)

        row_hint = QSize(0, ROW_HEIGHT)
        for index, group in enumerate(groups.values()):
            first = group["rows"][0]
            total = sum(self._line_amount(r) for r in group["rows"])
            parent = QTreeWidgetItem([
                group["po_no"] or "(no PO)",
                group["supplier"] or "",
                _date_only(first.get("date_received")),
                f"{len(group['rows'])} item(s)",
                "", "", "",
                _money(total),
                first.get("received_by_name") or "",
                "",
            ])
            parent.setSizeHint(0, row_hint)
            parent.setTextAlignment(7, Qt.AlignRight | Qt.AlignVCenter)
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            self.tree.addTopLevelItem(parent)
            for row in group["rows"]:
                child = QTreeWidgetItem([
                    row.get("item_name") or "",
                    "",
                    _date_only(row.get("date_received")),
                    row.get("item_type") or "",
                    str(row.get("qty_received") or ""),
                    row.get("unit") or "",
                    _money(row.get("price")),
                    _money(self._line_amount(row)),
                    row.get("received_by_name") or "",
                    "",
                ])
                child.setSizeHint(0, row_hint)
                for col in (4, 6, 7):
                    child.setTextAlignment(col, Qt.AlignRight | Qt.AlignVCenter)
                child.setData(0, Qt.UserRole, row)
                parent.addChild(child)
                self.tree.setItemWidget(child, COL_ACTION, self._make_actions(row))
            if index == 0:
                parent.setExpanded(True)

    def _make_actions(self, row: dict[str, Any]) -> QWidget:
        is_property = (row.get("item_type") or "").lower() == "property"
        wrap = QWidget()
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(4)

        history = QPushButton()
        history.setIcon(self.style().standardIcon(QStyle.SP_FileDialogDetailedView))
        history.setToolTip("Receive history")
        history.setAccessibleName("Receive history")
        history.clicked.connect(lambda _c, r=row: self.open_history(r))
        lay.addWidget(history)

        edit = QPushButton()
        edit.setIcon(self.style().standardIcon(QStyle.SP_FileDialogContentsView))
        edit.setToolTip("Edit incoming record")
        edit.setAccessibleName("Edit incoming record")
        edit.clicked.connect(lambda _c, r=row: self.open_edit(r))
        lay.addWidget(edit)

        delete = QPushButton()
        delete.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        delete.setObjectName("Danger")
        delete.setToolTip("Delete incoming record")
        delete.setAccessibleName("Delete incoming record")
        delete.clicked.connect(lambda _c, r=row: self.delete_log(r))
        lay.addWidget(delete)

        for btn in (history, edit, delete):
            btn.setFixedSize(32, 28)
            btn.setIconSize(QSize(16, 16))
            btn.setStyleSheet("padding: 2px;")
            btn.setCursor(Qt.PointingHandCursor)
        if is_property:
            edit.setEnabled(False)
            edit.setToolTip("Property records are managed in the Property tab.")
            delete.setEnabled(False)
            delete.setToolTip("Property records are managed in the Property tab.")
        return wrap

    @staticmethod
    def _line_amount(row: dict[str, Any]) -> float:
        po_qty = safe_float(row.get("po_qty"))
        po_price = safe_float(row.get("po_unit_price"))
        if po_qty > 0 and po_price > 0:
            return po_qty * po_price
        return safe_float(row.get("qty_received")) * safe_float(row.get("price"))

    # --------------------------------------------------------------- actions
    def _on_double_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        row = item.data(0, Qt.UserRole)
        if isinstance(row, dict):
            self.open_history(row)

    def open_add_incoming(self) -> None:
        dialog = IncomingDialog(self, self.user)
        dialog.saved.connect(self.refresh)
        dialog.exec()

    def open_history(self, row: dict[str, Any]) -> None:
        ReceiveHistoryDialog(self, row).exec()

    def open_edit(self, row: dict[str, Any]) -> None:
        dialog = EditIncomingLogDialog(self, row)
        dialog.saved.connect(self.refresh)
        dialog.exec()

    def delete_log(self, row: dict[str, Any]) -> None:
        if not confirm(
            self,
            f"Delete the incoming record of '{row.get('item_name')}' "
            f"({row.get('qty_received')} {row.get('unit') or ''})?\n\n"
            "The received quantity will be deducted from the supply inventory.",
        ):
            return
        run_action(self, lambda: services.delete_supply_log(row["log_id"]), lambda _r: self.refresh())
