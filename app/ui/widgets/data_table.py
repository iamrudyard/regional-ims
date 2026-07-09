from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from app.ui.utils import as_text

# Column spec: (key, label, width). Width <= 0 means "stretch".
Column = tuple[str, str, int]


class _DictTableModel(QAbstractTableModel):
    def __init__(self, columns: list[Column], parent=None) -> None:
        super().__init__(parent)
        self.columns = columns
        self.rows: list[dict[str, Any]] = []
        self.formatters: dict[str, Callable[[Any], str]] = {}
        self.empty_message = "No records found."

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802 - Qt API
        if parent.isValid():
            return 0
        return len(self.rows) if self.rows else 1

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802 - Qt API
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        if not self.rows:
            if role == Qt.DisplayRole and index.column() == 0:
                return self.empty_message
            if role == Qt.TextAlignmentRole:
                return Qt.AlignLeft | Qt.AlignVCenter
            return None

        row = self.rows[index.row()]
        key = self.columns[index.column()][0]
        value = row.get(key)
        if role == Qt.DisplayRole:
            formatter = self.formatters.get(key)
            return formatter(value) if formatter else as_text(value)
        if role == Qt.TextAlignmentRole and isinstance(value, int | float) and not isinstance(value, bool):
            return Qt.AlignRight | Qt.AlignVCenter
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid() or not self.rows:
            return Qt.NoItemFlags
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.DisplayRole,
    ) -> Any:  # noqa: N802 - Qt API
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal and 0 <= section < len(self.columns):
            return self.columns[section][1]
        return section + 1

    def sort(self, column: int, order: Qt.SortOrder = Qt.AscendingOrder) -> None:
        if not (0 <= column < len(self.columns)) or not self.rows:
            return
        key = self.columns[column][0]
        reverse = order == Qt.DescendingOrder
        self.layoutAboutToBeChanged.emit()
        self.rows.sort(key=lambda row: self._sort_value(row.get(key)), reverse=reverse)
        self.layoutChanged.emit()

    def set_formatter(self, key: str, formatter: Callable[[Any], str]) -> None:
        self.formatters[key] = formatter
        if self.rowCount() > 0 and self.columnCount() > 0:
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1))

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self.rows = list(rows or [])
        self.endResetModel()

    @staticmethod
    def _sort_value(value: Any) -> tuple[int, Any]:
        if value is None:
            return (1, "")
        if isinstance(value, str):
            return (0, value.lower())
        return (0, value)


class DataTable(QTableView):
    """Read-only, row-selectable table backed by a model.

    Keeps the existing set_rows() / selected_row() API while using QTableView
    for scalable desktop grids.
    """

    rowActivated = Signal(dict)

    def __init__(self, columns: list[Column], parent=None):
        super().__init__(parent)
        self.columns = columns
        self._model = _DictTableModel(columns, self)

        self.setModel(self._model)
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

    def set_empty_message(self, message: str) -> None:
        self._model.empty_message = message
        if not self._model.rows and self._model.columnCount() > 0:
            self._model.dataChanged.emit(self._model.index(0, 0), self._model.index(0, 0))

    def set_formatter(self, key: str, formatter: Callable[[Any], str]) -> None:
        self._model.set_formatter(key, formatter)

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.clearSelection()
        self._model.set_rows(rows)

    def selected_row(self) -> dict[str, Any] | None:
        index = self.currentIndex()
        if not index.isValid() or not self._model.rows:
            return None
        row_index = index.row()
        if not (0 <= row_index < len(self._model.rows)):
            return None
        return self._model.rows[row_index]

    def _emit_activated(self, _index: QModelIndex = QModelIndex()) -> None:
        row = self.selected_row()
        if row is not None:
            self.rowActivated.emit(row)
