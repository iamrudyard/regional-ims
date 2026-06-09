"""Dashboard summary aggregates."""
from __future__ import annotations

from typing import Any

from app.core.database import query


def dashboard_summary() -> dict[str, Any]:
    total = query("SELECT COALESCE(SUM(COALESCE(qty, 0) * COALESCE(price, 0)), 0) AS total FROM tbl_supplies")[0]["total"]
    unassigned = query("SELECT COUNT(*) AS total FROM tbl_property WHERE custodian IS NULL")[0]["total"]
    low_stock = query("SELECT COUNT(*) AS total FROM tbl_supplies WHERE qty <= 10")[0]["total"]
    ris = query("SELECT COUNT(*) AS total FROM tbl_ris")[0]["total"]
    return {
        "totalSuppliesValue": total,
        "unassignedPropertyItems": unassigned,
        "lowStockItems": low_stock,
        "openRisRequests": ris,
    }
