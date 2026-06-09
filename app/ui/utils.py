from __future__ import annotations

import re
from datetime import date
from typing import Any, Callable

from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor

from app.core.errors import ApiError
from app.ui.constants import APP_TITLE


# --------------------------------------------------------------------------- #
# Value coercion helpers (desktop value coercion).
# --------------------------------------------------------------------------- #
def as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def safe_int(value: Any) -> int | None:
    try:
        return int(str(value if value is not None else "").strip())
    except (TypeError, ValueError):
        return None


def safe_float(value: Any) -> float:
    try:
        return float(str(value if value is not None else "0").strip() or 0)
    except (TypeError, ValueError):
        return 0.0


def round_money(value: Any) -> float:
    return round(safe_float(value), 2)


def today_iso_date() -> str:
    return date.today().isoformat()


def normalize_token(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def normalize_words(value: str | None) -> str:
    return " ".join((value or "").lower().split())


def to_whole_number(value: str | int | float | None, fallback: int = 0) -> int:
    try:
        return int(float(value if value is not None else fallback))
    except (TypeError, ValueError):
        return fallback


def parse_serial_numbers(value: str) -> list[str]:
    return [token.strip() for token in re.split(r"[\n,]+", value or "") if token.strip()]


def suggest_short_item_name(description: str) -> str:
    normalized = " ".join((description or "").split())
    if not normalized:
        return ""
    candidate = " ".join(normalized.split(" ")[:3])
    return candidate[:32].strip()


PROPERTY_TYPE_TOKENS = {
    "itequipment",
    "spareparts",
    "furniturefixture",
    "appliances",
    "officeequipment",
    "motorvehicle",
}
CONVERTIBLE_CONSUMABLE_UNITS = {
    "box", "boxes", "pack", "packs", "dozen", "dozens",
    "case", "cases", "bundle", "bundles",
}


# --------------------------------------------------------------------------- #
# UI feedback helpers.
# --------------------------------------------------------------------------- #
def run_action(
    parent: QWidget | None,
    fn: Callable[[], Any],
    on_success: Callable[[Any], None] | None = None,
) -> None:
    """Run a backend call, surfacing ApiError / unexpected errors as dialogs.

    Synchronous (like the Tkinter original) but shows a busy cursor so the UI
    reads as responsive during the database round-trip.
    """
    QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
    try:
        result = fn()
    except ApiError as exc:
        QApplication.restoreOverrideCursor()
        QMessageBox.critical(parent, APP_TITLE, exc.message)
        return
    except Exception as exc:  # noqa: BLE001 - surface any backend failure
        QApplication.restoreOverrideCursor()
        QMessageBox.critical(parent, APP_TITLE, str(exc))
        return
    QApplication.restoreOverrideCursor()
    if on_success:
        on_success(result)


def info(parent: QWidget | None, message: str) -> None:
    QMessageBox.information(parent, APP_TITLE, message)


def warn(parent: QWidget | None, message: str) -> None:
    QMessageBox.warning(parent, APP_TITLE, message)


def confirm(parent: QWidget | None, message: str) -> bool:
    reply = QMessageBox.question(
        parent, APP_TITLE, message,
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
    )
    return reply == QMessageBox.Yes
