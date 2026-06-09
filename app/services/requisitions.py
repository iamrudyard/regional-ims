"""Requisition (RIS) and property transfer (PTR) slips, plus request logs."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.core.database import execute_in, query, transaction
from app.core.errors import ApiError
from app.services._helpers import normalize, pad_sequence
from app.services.properties import insert_property_movement
from app.services.supplies import find_supply_for_update, insert_supply_movement


def request_logs(start_date: str | None, end_date: str | None, search: str | None) -> list[dict[str, Any]]:
    rows = query(
        """
        SELECT DATE_FORMAT(r.date_requested, '%%Y-%%m-%%d %%H:%%i:%%s') AS date_requested,
               r.ris_no, po.po_no, r.item_name, COALESCE(r.requested_qty, 0) AS qty,
               CASE WHEN COALESCE(r.requested_qty, 0) = 0 THEN COALESCE(r.amount, 0)
                    ELSE ROUND(COALESCE(r.amount, 0) / r.requested_qty, 2) END AS price,
               e.full_name AS requested_by, u.full_name AS released_by
        FROM tbl_ris r
        LEFT JOIN tbl_employee e ON e.employee_id = r.employee_id
        LEFT JOIN tbl_user u ON u.user_id = r.released_by
        LEFT JOIN tbl_supplies_received_logs l ON l.stock_id = r.stock_id
          AND l.receive_log_id = (
            SELECT l2.receive_log_id FROM tbl_supplies_received_logs l2
            WHERE l2.stock_id = r.stock_id
            ORDER BY l2.date_received DESC, l2.receive_log_id DESC
            LIMIT 1
          )
        LEFT JOIN tbl_po_number po ON po.po_id = l.po_id
        WHERE r.date_requested BETWEEN %s AND %s
        ORDER BY r.date_requested DESC, r.ris_id DESC
        """,
        [f"{start_date or '1900-01-01'} 00:00:00", f"{end_date or '2999-12-31'} 23:59:59"],
    )
    term = normalize(search)
    if not term:
        return rows
    return [row for row in rows if term in normalize(" ".join(str(row.get(k) or "") for k in row.keys()))]


def generate_ris_no(conn, requested_at: datetime) -> str:
    prefix = f"RIS-{requested_at:%Y-%m}"
    with conn.cursor() as cur:
        cur.execute("SELECT GET_LOCK(%s, 10) AS acquired", [f"tbl_ris:{prefix}"])
        if int((cur.fetchone() or {}).get("acquired") or 0) != 1:
            raise ApiError(500, "Unable to generate RIS number at the moment. Please try again.")
        try:
            cur.execute("SELECT ris_no FROM tbl_ris WHERE ris_no LIKE %s ORDER BY ris_id DESC LIMIT 1", [f"{prefix}-%"])
            row = cur.fetchone()
            last = int(str((row or {}).get("ris_no") or "0").split("-")[-1] or 0)
            return f"{prefix}-{pad_sequence(last + 1)}"
        finally:
            cur.execute("SELECT RELEASE_LOCK(%s)", [f"tbl_ris:{prefix}"])


def parse_supply_id(stock_no: str | None) -> int | None:
    match = re.match(r"^SUP-(\d+)$", (stock_no or "").strip(), re.I)
    return int(match.group(1)) if match else None


def create_ris(data: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    items = data.get("items") or []
    if not items:
        raise ApiError(400, "At least one RIS item is required.")
    with transaction() as conn:
        now = datetime.now()
        ris_no = generate_ris_no(conn, now)
        with conn.cursor() as cur:
            cur.execute("SELECT full_name FROM tbl_employee WHERE employee_id = %s LIMIT 1", [data["employeeId"]])
            employee_name = ((cur.fetchone() or {}).get("full_name") or "").strip() or None
        created = []
        for item in items:
            supply_id = item.get("supplyId") or parse_supply_id(item.get("stockNo"))
            if not supply_id:
                raise ApiError(400, "A valid supply reference is required.")
            supply = find_supply_for_update(conn, int(supply_id))
            if not supply:
                raise ApiError(404, f"Supply '{supply_id}' not found.")
            qty = float(item.get("requestedQty") or 0)
            if qty <= 0:
                raise ApiError(400, "Requested quantity must be greater than zero.")
            if qty > float(supply.get("qty") or 0):
                raise ApiError(400, f"Requested quantity exceeds available balance for '{supply['item_name']}'.")
            balance = float(supply.get("qty") or 0) - qty
            amount = item.get("amount") if item.get("amount") is not None else float(supply.get("price") or 0) * qty
            ris_id = execute_in(conn, "INSERT INTO tbl_ris (ris_no, stock_id, item_name, description, cat_id, requested_qty, unit, amount, employee_id, office_id, date_requested, released_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", [ris_no, supply.get("stock_id"), supply["item_name"], supply.get("description"), supply.get("category_id"), qty, item.get("unit") or supply.get("unit"), amount, data["employeeId"], data.get("officeId"), now, user_id])
            execute_in(conn, "UPDATE tbl_supplies SET qty = %s, is_active = %s WHERE supply_id = %s", [balance, 1 if balance > 0 else 0, supply_id])
            insert_supply_movement(conn, {"supplyId": supply_id, "transactionType": "Out", "referenceType": "RIS", "referenceNo": ris_no, "description": supply["item_name"], "itemName": supply["item_name"], "qty": qty, "unit": item.get("unit") or supply.get("unit"), "unitPrice": supply.get("price") or 0, "balanceAfter": balance, "requestedBy": employee_name, "issuedTo": employee_name, "remarks": f"Issued through RIS {ris_no}"})
            created.append({"ris_id": ris_id, "ris_no": ris_no, **item})
    return {"ris_no": ris_no, "employeeId": data["employeeId"], "officeId": data.get("officeId"), "createdCount": len(created), "items": created}


def ris_rows(start_date: str | None, end_date: str | None) -> list[dict[str, Any]]:
    return query(
        """
        SELECT r.ris_id, r.ris_no, s.stock_no, r.item_name, r.requested_qty, r.date_requested
        FROM tbl_ris r
        LEFT JOIN tbl_control_stock_no s ON s.stock_id = r.stock_id
        WHERE DATE(r.date_requested) BETWEEN %s AND %s
        ORDER BY r.ris_id DESC
        """,
        [start_date or "1900-01-01", end_date or "2999-12-31"],
    )


def create_ptr(data: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    ptr_no = f"PTR-{datetime.now():%Y}-{str(int(datetime.now().timestamp()))[-6:]}"
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT property_id, parent_property_id, item_name, qty, unit, unit_cost, serial_no, custodian, office_id, item_status FROM tbl_property WHERE property_id = %s LIMIT 1 FOR UPDATE", [data["propertyId"]])
            prop = cur.fetchone()
        if not prop:
            raise ApiError(404, f"Property '{data['propertyId']}' not found.")
        root_id = prop.get("parent_property_id") or prop["property_id"]
        with conn.cursor() as cur:
            cur.execute("SELECT property_id, parent_property_id, custodian, office_id, item_status FROM tbl_property WHERE property_id = %s OR parent_property_id = %s ORDER BY property_id ASC FOR UPDATE", [root_id, root_id])
            group_rows = cur.fetchall()
        ids = [row["property_id"] for row in group_rows] if prop.get("parent_property_id") is None else [prop["property_id"]]
        next_status = "Disposed" if data["transferType"] == "Donation" else "Assigned"
        ptr_id = execute_in(conn, "INSERT INTO tbl_ptr (property_id, transfer_type, transfer_to, qty, unit, amount, transfer_reason, released_by, received_by, date_transfer, serial_no) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s)", [data["propertyId"], data["transferType"], data["transferTo"], data["qty"], data.get("unit") or prop.get("unit"), data.get("amount") or prop.get("unit_cost") or 0, data.get("transferReason"), user_id, data.get("receivedBy"), ptr_no])
        execute_in(conn, f"UPDATE tbl_property SET item_status = %s WHERE property_id IN ({', '.join(['%s'] * len(ids))})", [next_status, *ids])
        for row in group_rows:
            if row["property_id"] in ids:
                insert_property_movement(conn, {"propertyId": row["property_id"], "parentPropertyId": row.get("parent_property_id"), "transactionType": "DISPOSED" if data["transferType"] == "Donation" else "TRANSFERRED", "referenceType": "DISPOSAL" if data["transferType"] == "Donation" else "TRANSFER", "referenceNo": ptr_no, "fromCustodian": row.get("custodian"), "fromOfficeId": row.get("office_id"), "previousStatus": row.get("item_status"), "newStatus": next_status, "remarks": " | ".join([x for x in [data.get("transferTo"), data.get("transferReason")] if x]) or None, "createdBy": user_id})
    return {"ptr_id": ptr_id, "ptr_no": ptr_no, **data}


def ptr_rows(start_date: str | None, end_date: str | None) -> list[dict[str, Any]]:
    return query(
        "SELECT ptr_id, property_id, transfer_type, transfer_to, qty, date_transfer FROM tbl_ptr WHERE DATE(date_transfer) BETWEEN %s AND %s ORDER BY ptr_id DESC",
        [start_date or "1900-01-01", end_date or "2999-12-31"],
    )


