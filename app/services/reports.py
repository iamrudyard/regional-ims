"""Read-only report queries (RIS / PTR / PAR)."""
from __future__ import annotations

from typing import Any

from app.core.database import query


def report_ris(start_date: str | None, end_date: str | None) -> list[dict[str, Any]]:
    return query(
        """
        SELECT r.ris_no, COALESCE(s.stock_no, '') AS stock_no, r.item_name, COALESCE(r.requested_qty, 0) AS requested_qty, r.date_requested
        FROM tbl_ris r
        LEFT JOIN tbl_control_stock_no s ON s.stock_id = r.stock_id
        WHERE r.date_requested BETWEEN %s AND %s
        ORDER BY r.date_requested DESC
        """,
        [f"{start_date or '1900-01-01'} 00:00:00", f"{end_date or '2999-12-31'} 23:59:59"],
    )


def report_ptr(start_date: str | None, end_date: str | None) -> list[dict[str, Any]]:
    return query(
        """
        SELECT ptr_id, property_id, transfer_type, transfer_to, COALESCE(qty, 0) AS qty, date_transfer
        FROM tbl_ptr
        WHERE date_transfer BETWEEN %s AND %s
        ORDER BY date_transfer DESC
        """,
        [f"{start_date or '1900-01-01'} 00:00:00", f"{end_date or '2999-12-31'} 23:59:59"],
    )


def report_par() -> list[dict[str, Any]]:
    return query(
        """
        SELECT p.property_no, p.item_name, e.full_name AS employee_name, o.office_fou AS office
        FROM tbl_property p
        LEFT JOIN tbl_employee e ON e.employee_id = p.custodian
        LEFT JOIN tbl_office_code o ON o.id = p.office_id
        WHERE p.custodian IS NOT NULL
        ORDER BY p.property_id DESC
        """
    )


