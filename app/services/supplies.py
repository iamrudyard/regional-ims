"""Supply inventory, stock movements, and supply CRUD."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.database import column_exists, execute, execute_in, query, transaction
from app.core.errors import ApiError
from app.services._helpers import normalize, supply_stock_no, whole


def supplies(search: str | None = None) -> list[dict[str, Any]]:
    term = f"%{search or ''}%"
    date_col = "s.updated_at" if column_exists("tbl_supplies", "updated_at") else "s.created_at"
    stock_join = "LEFT JOIN tbl_control_stock_no cs ON cs.stock_id = s.stock_id" if column_exists("tbl_supplies", "stock_id") else ""
    stock_expr = "COALESCE(cs.stock_no, CONCAT('SUP-', LPAD(s.supply_id, 6, '0')))" if stock_join else "CONCAT('SUP-', LPAD(s.supply_id, 6, '0'))"
    desc_expr = "s.description" if column_exists("tbl_supplies", "description") else "s.item_name"
    reorder_expr = "s.reorder_level" if column_exists("tbl_supplies", "reorder_level") else "0"
    active_expr = "s.is_active" if column_exists("tbl_supplies", "is_active") else "1"
    return query(
        f"""
        SELECT s.supply_id, {stock_expr} AS stock_no, s.item_name, {desc_expr} AS description,
               s.category_id, s.qty, s.unit, s.price, {reorder_expr} AS reorder_level,
               {active_expr} AS is_active, {date_col} AS date_received
        FROM tbl_supplies s
        {stock_join}
        WHERE {stock_expr} LIKE %s OR s.item_name LIKE %s OR COALESCE({desc_expr}, '') LIKE %s
        ORDER BY s.supply_id DESC
        """,
        [term, term, term],
    )


def supply_optional_expr(column_name: str, fallback: str) -> str:
    if column_exists("tbl_supplies", column_name):
        return column_name
    return f"{fallback} AS {column_name}"


def insert_supply_inventory(conn, data: dict[str, Any]) -> int:
    columns = ["item_name", "category_id", "qty", "unit", "price"]
    values = [data["itemName"], data.get("categoryId"), data.get("qty"), data.get("unit"), data.get("price")]
    if column_exists("tbl_supplies", "description"):
        columns.insert(1, "description")
        values.insert(1, data.get("description") or data["itemName"])
    if column_exists("tbl_supplies", "supplier_id"):
        columns.append("supplier_id")
        values.append(data.get("supplierId"))
    if column_exists("tbl_supplies", "reorder_level"):
        columns.append("reorder_level")
        values.append(data.get("reorderLevel") or 0)
    if column_exists("tbl_supplies", "is_active"):
        columns.append("is_active")
        values.append(data.get("isActive", 1))

    placeholders = ", ".join(["%s"] * len(columns))
    return execute_in(
        conn,
        f"INSERT INTO tbl_supplies ({', '.join(columns)}) VALUES ({placeholders})",
        values,
    )


def update_supply_inventory(conn, supply_id: int, data: dict[str, Any]) -> None:
    assignments = ["item_name = %s", "category_id = %s", "qty = %s", "unit = %s", "price = %s"]
    values = [data["itemName"], data.get("categoryId"), data.get("qty"), data.get("unit"), data.get("price")]
    if column_exists("tbl_supplies", "description"):
        assignments.insert(1, "description = %s")
        values.insert(1, data.get("description") or data["itemName"])
    if column_exists("tbl_supplies", "supplier_id"):
        assignments.append("supplier_id = %s")
        values.append(data.get("supplierId"))
    if column_exists("tbl_supplies", "is_active"):
        assignments.append("is_active = %s")
        values.append(data.get("isActive", 1))
    values.append(supply_id)
    execute_in(conn, f"UPDATE tbl_supplies SET {', '.join(assignments)} WHERE supply_id = %s", values)


def find_supply_for_update(conn, supply_id: int) -> dict[str, Any] | None:
    description_expr = supply_optional_expr("description", "item_name")
    stock_expr = supply_optional_expr("stock_id", "NULL")
    supplier_expr = supply_optional_expr("supplier_id", "NULL")
    reorder_expr = supply_optional_expr("reorder_level", "0")
    active_expr = supply_optional_expr("is_active", "1")
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT supply_id, item_name, {description_expr}, category_id, {stock_expr},
                   qty, unit, price, {supplier_expr}, {reorder_expr}, {active_expr}
            FROM tbl_supplies
            WHERE supply_id = %s
            LIMIT 1 FOR UPDATE
            """,
            [supply_id],
        )
        return cur.fetchone()


def find_supply_by_name(conn, item_name: str, category_id: int | None, for_update: bool = False) -> dict[str, Any] | None:
    description_expr = supply_optional_expr("description", "item_name")
    supplier_expr = supply_optional_expr("supplier_id", "NULL")
    reorder_expr = supply_optional_expr("reorder_level", "0")
    active_expr = supply_optional_expr("is_active", "1")
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT supply_id, item_name, {description_expr}, category_id, qty, unit, price,
                   {supplier_expr}, {reorder_expr}, {active_expr}
            FROM tbl_supplies
            WHERE LOWER(TRIM(item_name)) = LOWER(TRIM(%s))
              AND ((category_id IS NULL AND %s IS NULL) OR category_id = %s)
            LIMIT 1 {'FOR UPDATE' if for_update else ''}
            """,
            [item_name, category_id, category_id],
        )
        return cur.fetchone()


def insert_supply_movement(conn, data: dict[str, Any]) -> None:
    execute_in(
        conn,
        """
        INSERT INTO tbl_supply_movements
        (supply_id, transaction_type, reference_type, reference_no, po_id, description, item_name, specification,
         qty, unit, unit_price, balance_after, transaction_date, requested_by, issued_to, remarks)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [
            data["supplyId"],
            data["transactionType"],
            data.get("referenceType"),
            data.get("referenceNo"),
            data.get("poId"),
            data.get("description"),
            data["itemName"],
            data.get("specification"),
            data["qty"],
            data.get("unit"),
            data.get("unitPrice") or 0,
            data["balanceAfter"],
            data.get("transactionDate") or datetime.now(),
            data.get("requestedBy"),
            data.get("issuedTo"),
            data.get("remarks"),
        ],
    )


def create_supply(data: dict[str, Any], user_id: int) -> dict[str, Any]:
    with transaction() as conn:
        qty = max(0, whole(data.get("qty")))
        supply_id = insert_supply_inventory(
            conn,
            {
                "itemName": data["itemName"],
                "description": data["itemName"],
                "categoryId": data.get("categoryId"),
                "qty": qty,
                "unit": data.get("unit"),
                "price": data.get("price"),
                "supplierId": data.get("supplierId"),
                "reorderLevel": 0,
                "isActive": 1,
            },
        )
        if qty:
            insert_supply_movement(
                conn,
                {
                    "supplyId": supply_id,
                    "transactionType": "Adjustment",
                    "referenceType": "Adjustment",
                    "referenceNo": supply_stock_no(supply_id),
                    "description": data["itemName"],
                    "itemName": data["itemName"],
                    "qty": qty,
                    "unit": data.get("unit"),
                    "unitPrice": data.get("price"),
                    "balanceAfter": qty,
                    "transactionDate": data.get("dateReceived"),
                    "remarks": f"Manual supply creation by user {user_id}",
                },
            )
        return {"supply_id": supply_id, "stock_no": supply_stock_no(supply_id), **data}


def update_supply(supply_id: int, data: dict[str, Any]) -> dict[str, Any]:
    with transaction() as conn:
        current = find_supply_for_update(conn, supply_id)
        if not current:
            raise ApiError(404, f"Supply '{supply_id}' not found.")
        next_qty = max(0, whole(data.get("qty")))
        update_supply_inventory(
            conn,
            supply_id,
            {
                "itemName": data["itemName"],
                "description": current.get("description") or data["itemName"],
                "categoryId": data.get("categoryId"),
                "qty": next_qty,
                "unit": data.get("unit"),
                "price": data.get("price"),
                "supplierId": data.get("supplierId") or current.get("supplier_id"),
                "isActive": 1 if next_qty > 0 else current.get("is_active", 1),
            },
        )
        delta = next_qty - int(current.get("qty") or 0)
        if delta or normalize(current.get("item_name")) != normalize(data["itemName"]):
            insert_supply_movement(
                conn,
                {
                    "supplyId": supply_id,
                    "transactionType": "Adjustment",
                    "referenceType": "Adjustment",
                    "referenceNo": supply_stock_no(supply_id),
                    "description": data["itemName"],
                    "itemName": data["itemName"],
                    "qty": delta,
                    "unit": data.get("unit"),
                    "unitPrice": data.get("price"),
                    "balanceAfter": next_qty,
                    "remarks": "Manual supply update",
                },
            )
    return {"supply_id": supply_id, "stock_no": supply_stock_no(supply_id), **data}


def delete_supply(supply_id: int) -> None:
    execute("DELETE FROM tbl_supplies WHERE supply_id = %s", [supply_id])


