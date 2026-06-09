"""Purchase order lookups (tbl_po_number + views_purchase_order)."""
from __future__ import annotations

from typing import Any

from app.core.database import column_exists, query, table_exists


def po_number_column() -> str | None:
    if not table_exists("tbl_po_number"):
        return None
    for candidate in ("po_no", "PO_No", "po_number", "po_num", "pono"):
        if column_exists("tbl_po_number", candidate):
            return candidate
    return None


def resolve_po_id(po_no: str, conn=None) -> int | None:
    column = po_number_column()
    if not column:
        return None
    sql = f"SELECT po_id FROM tbl_po_number WHERE LOWER(TRIM({column})) = LOWER(TRIM(%s)) LIMIT 1"
    if conn:
        with conn.cursor() as cur:
            cur.execute(sql, [po_no])
            row = cur.fetchone()
            return int(row["po_id"]) if row else None
    rows = query(sql, [po_no])
    return int(rows[0]["po_id"]) if rows else None


def po_header(po_no: str, conn=None) -> dict[str, Any] | None:
    if not table_exists("tbl_po_number"):
        return None
    sql = """
        SELECT po_id, po_no, pr_no, po_date, supplier_name, mode_of_procurement,
               place_of_delivery, date_of_delivery, status
        FROM tbl_po_number
        WHERE LOWER(TRIM(po_no)) = LOWER(TRIM(%s))
        LIMIT 1
    """
    if conn:
        with conn.cursor() as cur:
            cur.execute(sql, [po_no])
            return cur.fetchone()
    rows = query(sql, [po_no])
    return rows[0] if rows else None


def resolve_supplier_id(name: str | None) -> int | None:
    supplier = (name or "").strip()
    if not supplier:
        return None
    for view in ("views_suppliers", "view_suppliers"):
        if not table_exists(view):
            continue
        for id_col in ("supplier_id", "id"):
            if not column_exists(view, id_col):
                continue
            for name_col in ("supplier", "supplier_name", "bidder_name", "name", "company_name"):
                if not column_exists(view, name_col):
                    continue
                rows = query(
                    f"SELECT {id_col} AS supplier_id FROM {view} WHERE LOWER(TRIM({name_col})) = LOWER(TRIM(%s)) LIMIT 1",
                    [supplier],
                )
                if rows:
                    return int(rows[0]["supplier_id"])
    return None


def purchase_order(po_no: str) -> dict[str, Any] | None:
    header = po_header(po_no)
    rows: list[dict[str, Any]] = []
    if table_exists("views_purchase_order"):
        rows = query(
            """
            SELECT PO_No AS po_no, Description AS description, Quantity AS quantity, Unit AS unit,
                   Price AS price, Amount AS amount, Mode_of_Procurement AS mode_of_procurement,
                   Bidder_Name AS bidder_name, Place_Of_Delivery AS place_of_delivery,
                   Date_of_Delivery AS date_of_delivery, Type AS type
            FROM views_purchase_order
            WHERE PO_No = %s
            """,
            [po_no],
        )
    if not header and not rows:
        return None
    first = rows[0] if rows else {}
    supplier_name = (header or {}).get("supplier_name") or first.get("bidder_name")
    return {
        "poId": (header or {}).get("po_id") or resolve_po_id(po_no),
        "poNo": (header or {}).get("po_no") or first.get("po_no") or po_no,
        "bidderName": supplier_name,
        "supplierId": resolve_supplier_id(supplier_name),
        "placeOfDelivery": (header or {}).get("place_of_delivery") or first.get("place_of_delivery"),
        "dateOfDelivery": (header or {}).get("date_of_delivery") or first.get("date_of_delivery"),
        "modeOfProcurement": (header or {}).get("mode_of_procurement") or first.get("mode_of_procurement"),
        "items": [
            {
                "description": row.get("description"),
                "unit": row.get("unit"),
                "quantity": row.get("quantity"),
                "price": row.get("price"),
                "amount": row.get("amount"),
                "type": row.get("type"),
            }
            for row in rows
        ],
    }


def po_numbers_by_ids(ids: list[int | None]) -> dict[int, str]:
    column = po_number_column()
    clean = sorted({int(item) for item in ids if item})
    if not column or not clean:
        return {}
    placeholders = ", ".join(["%s"] * len(clean))
    rows = query(f"SELECT po_id, {column} AS po_no FROM tbl_po_number WHERE po_id IN ({placeholders})", clean)
    return {int(row["po_id"]): row["po_no"] for row in rows}


def supplier_names_by_po(po_numbers: list[str | None]) -> dict[str, str]:
    clean = sorted({item for item in po_numbers if item})
    if not clean or not table_exists("tbl_po_number"):
        return {}
    placeholders = ", ".join(["%s"] * len(clean))
    rows = query(f"SELECT po_no, supplier_name FROM tbl_po_number WHERE po_no IN ({placeholders})", clean)
    return {row["po_no"]: row["supplier_name"] for row in rows if row.get("supplier_name")}


