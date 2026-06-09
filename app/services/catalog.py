"""Categories and control stock numbers."""
from __future__ import annotations

from typing import Any

from app.core.database import column_exists, execute, query
from app.core.errors import ApiError


def categories() -> list[dict[str, Any]]:
    return query("SELECT cat_id, cat_code, cat_name, tooltip FROM tbl_category_code ORDER BY cat_code ASC")


def create_category(data: dict[str, Any]) -> dict[str, Any]:
    cat_id = execute(
        "INSERT INTO tbl_category_code (cat_code, cat_name, tooltip) VALUES (%s, %s, %s)",
        [data["catCode"], data["catName"], data.get("tooltip")],
    )
    return {"cat_id": cat_id, "cat_code": data["catCode"], "cat_name": data["catName"], "tooltip": data.get("tooltip")}


def update_category(cat_id: int, data: dict[str, Any]) -> dict[str, Any]:
    execute(
        "UPDATE tbl_category_code SET cat_code = %s, cat_name = %s, tooltip = %s WHERE cat_id = %s",
        [data["catCode"], data["catName"], data.get("tooltip"), cat_id],
    )
    return {"cat_id": cat_id, "cat_code": data["catCode"], "cat_name": data["catName"], "tooltip": data.get("tooltip")}


def stock_numbers() -> list[dict[str, Any]]:
    return query("SELECT stock_id, stock_no, item_name, unit FROM tbl_control_stock_no ORDER BY stock_no ASC")


def create_stock_number(data: dict[str, Any]) -> dict[str, Any]:
    stock_no = data["stockNo"].strip()
    if query("SELECT stock_id FROM tbl_control_stock_no WHERE stock_no = %s LIMIT 1", [stock_no]):
        raise ApiError(409, f"Stock No {stock_no} already exists.")
    stock_id = execute(
        "INSERT INTO tbl_control_stock_no (stock_no, item_name, unit) VALUES (%s, %s, %s)",
        [stock_no, data["itemName"].strip(), data.get("unit")],
    )
    return {"stock_id": stock_id, "stock_no": stock_no, "item_name": data["itemName"].strip(), "unit": data.get("unit")}


def find_stock_by_no(conn, stock_no: str) -> dict[str, Any] | None:
    select_category = "category_id" if column_exists("tbl_control_stock_no", "category_id") else "NULL AS category_id"
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT stock_id, stock_no, item_name, {select_category}
            FROM tbl_control_stock_no
            WHERE stock_no = %s
            LIMIT 1
            """,
            [stock_no],
        )
        return cur.fetchone()


