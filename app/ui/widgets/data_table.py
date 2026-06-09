from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
)

from app.ui.utils import as_text

# Column spec: (key, label, width). Width <= 0 means "stretch".
Column = tuple[str, str, int]


class DataTable(QTableWidget):
    """Read-only, row-selectable table backed by a list of dict rows.

    Mirrors the Tkinter DataTable API: set_rows() / selected_row().
    """

    rowActivated = Signal(dict)

    def __init__(self, columns: list[Column], parent=None):
        super().__init__(parent)
        self.columns = columns
        self._rows: list[dict[str, Any]] = []
        self._formatters: dict[str, Callable[[Any], str]] = {}

        self.setColumnCount(len(columns))
        self.setHorizontalHeaderLabels([label for _key, label, _w in columns])
        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setSortingEnabled(True)
        self.setWordWrap(False)

        header = self.horizontalHeader()
        for index, (_key, _label, width) in enumerate(columns):
            if width <= 0:
                header.setSectionResizeMode(index, QHeaderView.Stretch)
            else:
                header.setSectionResizeMode(index, QHeaderView.Interactive)
                self.setColumnWidth(index, width)

        self.doubleClicked.connect(self._emit_activated)

    def set_formatter(self, key: str, formatter: Callable[[Any], str]) -> None:
        self._formatters[key] = formatter

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self._rows = list(rows or [])
        self.setSortingEnabled(False)
        self.setRowCount(len(self._rows))
        for r, row in enumerate(self._rows):
            for c, (key, _label, _w) in enumerate(self.columns):
                item = QTableWidgetItem(self._cell_text(row, key))
                item.setData(Qt.UserRole, r)
                self.setItem(r, c, item)
        self.setSortingEnabled(True)

    def _cell_text(self, row: dict[str, Any], key: str) -> str:
        value = row.get(key)
        formatter = self._formatters.get(key)
        return formatter(value) if formatter else as_text(value)

    def selected_row(self) -> dict[str, Any] | None:
        items = self.selectedItems()
        if not items:
            return None
        index = items[0].data(Qt.UserRole)
        if index is None or index >= len(self._rows):
            return None
        return self._rows[int(index)]

    def _emit_activated(self) -> None:
        row = self.selected_row()
        if row is not None:
            self.rowActivated.emit(row)
