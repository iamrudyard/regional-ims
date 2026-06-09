from __future__ import annotations

from typing import Any

from app import services


def offices() -> list[dict[str, Any]]:
    return services.offices()


def employees() -> list[dict[str, Any]]:
    return services.employees()


def categories() -> list[dict[str, Any]]:
    return services.categories()


def stock_numbers() -> list[dict[str, Any]]:
    return services.stock_numbers()
