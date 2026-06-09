from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import services
from app.ui.utils import as_text, run_action


class StatCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        caption = QLabel(title)
        caption.setObjectName("Section")
        self.value = QLabel("—")
        self.value.setObjectName("StatValue")
        layout.addWidget(caption)
        layout.addWidget(self.value)
        layout.addStretch(1)

    def set_value(self, text: str) -> None:
        self.value.setText(text)


class DashboardTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        header = QHBoxLayout()
        title = QLabel("Dashboard")
        title.setObjectName("Section")
        header.addWidget(title)
        header.addStretch(1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        outer.addLayout(header)

        grid = QGridLayout()
        grid.setSpacing(14)
        self.cards = {
            "totalSuppliesValue": StatCard("Total Supplies Value"),
            "unassignedPropertyItems": StatCard("Unassigned Property"),
            "lowStockItems": StatCard("Low Stock Items"),
            "openRisRequests": StatCard("RIS Records"),
        }
        positions = [(0, 0), (0, 1), (1, 0), (1, 1)]
        for (key, card), (r, c) in zip(self.cards.items(), positions):
            grid.addWidget(card, r, c)
        outer.addLayout(grid)
        outer.addStretch(1)

        self.refresh()

    def refresh(self) -> None:
        def success(data: dict[str, Any]) -> None:
            total = float(data.get("totalSuppliesValue") or 0)
            self.cards["totalSuppliesValue"].set_value(f"{total:,.2f}")
            self.cards["unassignedPropertyItems"].set_value(
                as_text(data.get("unassignedPropertyItems"))
            )
            self.cards["lowStockItems"].set_value(as_text(data.get("lowStockItems")))
            self.cards["openRisRequests"].set_value(as_text(data.get("openRisRequests")))

        run_action(self, services.dashboard_summary, success)
