from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui.utils import run_action
from app.ui.widgets.data_table import DataTable

Column = tuple[str, str, int]


class _DateRangeReport(QWidget):
    """A report with a start/end date filter, a Load button and a table."""

    def __init__(self, columns: list[Column], fetch: Callable[[str, str], list[dict[str, Any]]]):
        super().__init__()
        self._fetch = fetch
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Start"))
        self.start = QDateEdit()
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("yyyy-MM-dd")
        self.start.setDate(QDate(2000, 1, 1))
        toolbar.addWidget(self.start)
        toolbar.addWidget(QLabel("End"))
        self.end = QDateEdit()
        self.end.setCalendarPopup(True)
        self.end.setDisplayFormat("yyyy-MM-dd")
        self.end.setDate(QDate.currentDate())
        toolbar.addWidget(self.end)
        load = QPushButton("Load")
        load.setObjectName("Primary")
        load.clicked.connect(self.refresh)
        toolbar.addWidget(load)
        toolbar.addStretch(1)
        outer.addLayout(toolbar)

        self.table = DataTable(columns)
        self.table.set_empty_message("No report rows for the selected date range.")
        outer.addWidget(self.table)

        self.refresh()

    def refresh(self) -> None:
        start = self.start.date().toString("yyyy-MM-dd")
        end = self.end.date().toString("yyyy-MM-dd")
        run_action(self, lambda: self._fetch(start, end), self.table.set_rows)


class _SnapshotReport(QWidget):
    """A report with no date filter (current snapshot)."""

    def __init__(self, columns: list[Column], fetch: Callable[[], list[dict[str, Any]]]):
        super().__init__()
        self._fetch = fetch
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        toolbar = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(refresh)
        toolbar.addStretch(1)
        outer.addLayout(toolbar)

        self.table = DataTable(columns)
        self.table.set_empty_message("No report rows found.")
        outer.addWidget(self.table)

        self.refresh()

    def refresh(self) -> None:
        run_action(self, self._fetch, self.table.set_rows)


class ReportsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        self.ris = _DateRangeReport(
            [
                ("ris_no", "RIS No", 170),
                ("stock_no", "Stock No", 150),
                ("item_name", "Item Name", 0),
                ("requested_qty", "Qty", 100),
                ("date_requested", "Date Requested", 170),
            ],
            services.report_ris,
        )
        self.ptr = _DateRangeReport(
            [
                ("ptr_id", "PTR ID", 90),
                ("property_id", "Property ID", 110),
                ("transfer_type", "Type", 130),
                ("transfer_to", "Transferred To", 0),
                ("qty", "Qty", 90),
                ("date_transfer", "Date Transferred", 170),
            ],
            services.report_ptr,
        )
        self.par = _SnapshotReport(
            [
                ("property_no", "Property No", 170),
                ("item_name", "Item Name", 0),
                ("employee_name", "Custodian", 240),
                ("office", "Office", 200),
            ],
            services.report_par,
        )

        selector = QHBoxLayout()
        selector.addWidget(QLabel("Report"))
        self.picker = QComboBox()
        self.picker.setMinimumWidth(160)
        self.picker.addItems(["RIS", "PTR", "PAR"])
        self.picker.currentIndexChanged.connect(self._show_report)
        selector.addWidget(self.picker)
        selector.addStretch(1)
        outer.addLayout(selector)

        self.stack = QStackedWidget()
        for report in (self.ris, self.ptr, self.par):
            self.stack.addWidget(report)
        outer.addWidget(self.stack)

    def _show_report(self, index: int) -> None:
        self.stack.setCurrentIndex(index)

    def refresh(self) -> None:
        widget = self.stack.currentWidget()
        report_refresh = getattr(widget, "refresh", None)
        if callable(report_refresh):
            report_refresh()
