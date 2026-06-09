from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QWidget,
)

from app.ui.constants import APP_SUBTITLE, APP_TITLE
from app.ui.tabs.categories_tab import CategoriesTab
from app.ui.tabs.dashboard_tab import DashboardTab
from app.ui.tabs.employees_tab import EmployeesTab
from app.ui.tabs.incoming_tab import IncomingTab
from app.ui.tabs.property_tab import PropertyTab
from app.ui.tabs.reports_tab import ReportsTab
from app.ui.tabs.supplies_tab import SuppliesTab
from app.ui.tabs.users_tab import UsersTab


class MainWindow(QMainWindow):
    def __init__(self, user: dict[str, Any], on_logout: Callable[[], None]):
        super().__init__()
        self.user = user
        self.on_logout = on_logout
        self.setWindowTitle(f"{APP_TITLE} — {APP_SUBTITLE}")

        self._build_menu()
        self._build_tabs()
        self._build_status_bar()

        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(int(screen.width() * 0.9), int(screen.height() * 0.85))
        self.setMinimumSize(1000, 600)

    # ----------------------------------------------------------------- menu
    def _build_menu(self) -> None:
        bar = self.menuBar()

        file_menu = bar.addMenu("&File")
        logout = QAction("Logout", self)
        logout.setShortcut("Ctrl+L")
        logout.triggered.connect(self.logout)
        file_menu.addAction(logout)
        file_menu.addSeparator()
        quit_action = QAction("Exit", self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        settings_menu = bar.addMenu("&Settings")
        refresh = QAction("Refresh Current Screen", self)
        refresh.setShortcut("Ctrl+R")
        refresh.triggered.connect(self.refresh_current)
        settings_menu.addAction(refresh)

        help_menu = bar.addMenu("&Help")
        about = QAction("About", self)
        about.triggered.connect(self.show_about)
        help_menu.addAction(about)

    # ----------------------------------------------------------------- tabs
    def _build_tabs(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        pages = {
            "Dashboard": DashboardTab(self),
            "Incoming": IncomingTab(self, self.user),
            "Supplies": SuppliesTab(self, self.user),
            "Property": PropertyTab(self, self.user),
            "Categories": CategoriesTab(self),
            "Reports": ReportsTab(self),
            "Employees": EmployeesTab(self),
        }
        # Groups are separated by a non-clickable "│" divider tab.
        groups = [
            ["Dashboard", "Incoming"],
            ["Supplies", "Property", "Categories"],
            ["Reports"],
            ["Employees"],
        ]
        if self.user.get("role") == "Admin":
            pages["Users"] = UsersTab(self)
            groups[-1].append("Users")

        for group_index, group in enumerate(groups):
            if group_index > 0:
                self._add_separator()
            for name in group:
                self.tabs.addTab(pages[name], name)

        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

    def _add_separator(self) -> None:
        index = self.tabs.addTab(QWidget(), "│")
        self.tabs.setTabEnabled(index, False)

    # ----------------------------------------------------------- status bar
    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self.status_user = QLabel(
            f"Logged in: {self.user['full_name']} ({self.user['role']})"
        )
        self.status_module = QLabel("Module: Dashboard")
        self.clock = QLabel()
        bar.addWidget(self.status_user)
        bar.addWidget(self.status_module)
        bar.addPermanentWidget(self.clock)

        self._tick()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    def _tick(self) -> None:
        self.clock.setText(datetime.now().strftime("%Y-%m-%d %I:%M:%S %p"))

    # -------------------------------------------------------------- actions
    def _on_tab_changed(self, index: int) -> None:
        self.status_module.setText(f"Module: {self.tabs.tabText(index)}")

    def refresh_current(self) -> None:
        widget = self.tabs.currentWidget()
        refresh = getattr(widget, "refresh", None)
        if callable(refresh):
            refresh()

    def logout(self) -> None:
        reply = QMessageBox.question(
            self, APP_TITLE, "Log out of IMS Desktop?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._timer.stop()
            self.on_logout()

    def show_about(self) -> None:
        QMessageBox.information(
            self, APP_TITLE, f"{APP_TITLE}\n{APP_SUBTITLE}"
        )
