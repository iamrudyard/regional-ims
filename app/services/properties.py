"""Property records, property movements, and property CRUD."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.database import execute, execute_in, query, transaction
from app.core.errors import ApiError
from app.services._helpers import property_no


def insert_property_movement(conn, data: dict[str, Any]) -> None:
    execute_in(
        conn,
        """
        INSERT INTO tbl_property_movements
        (property_id, parent_property_id, transaction_type, reference_type, reference_no, from_custodian,
         to_custodian, from_office_id, to_office_id, previous_condition, new_condition,
         previous_status, new_status, remarks, transaction_date, created_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [
            data["propertyId"],
            data.get("parentPropertyId"),
            data["transactionType"],
            data.get("referenceType"),
            data.get("referenceNo"),
            data.get("fromCustodian"),
            data.get("toCustodian"),
            data.get("fromOfficeId"),
            data.get("toOfficeId"),
            data.get("previousCondition"),
            data.get("newCondition"),
            data.get("previousStatus"),
            data.get("newStatus"),
            data.get("remarks"),
            data.get("transactionDate") or datetime.now(),
            data.get("createdBy"),
        ],
    )


def insert_property_record(conn, data: dict[str, Any]) -> dict[str, Any]:
    prop_no = property_no(data["propertyNoSeed"])
    prop_id = execute_in(
        conn,
        """
        INSERT INTO tbl_property
        (receive_log_id, property_no, parent_property_id, item_name, category_id, description, qty,
         unit, unit_cost, serial_no, custodian, end_user, office_id, date_received, item_condition,
         item_status, invoice_no, po_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL, NULL, %s, 'Serviceable', 'Available', %s, %s)
        """,
        [
            data["receiveLogId"],
            prop_no,
            data.get("parentPropertyId"),
            data["itemName"],
            data.get("categoryId"),
            data.get("description"),
            data.get("qty") or 1,
            data.get("unit"),
            data.get("unitCost"),
            data.get("serialNo"),
            data["dateReceived"],
            data.get("invoiceNo"),
            data.get("poId"),
        ],
    )
    return {"propertyId": prop_id, "propertyNo": prop_no}


def incoming_properties() -> list[dict[str, Any]]:
    return query(
        "SELECT incoming_id, property_no, stock_no, item_name, item_status, received_date FROM tbl_property_incoming ORDER BY incoming_id DESC"
    )


def create_incoming_property(data: dict[str, Any]) -> dict[str, Any]:
    incoming_id = execute(
        """
        INSERT INTO tbl_property_incoming
        (property_no, stock_no, item_name, category_id, qty, unit, purchase_value, serial_no, received_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [data["propertyNo"], data["stockNo"], data["itemName"], data.get("categoryId"), data.get("qty") or 1, data.get("unit"), data.get("purchaseValue"), data.get("serialNo"), data.get("receivedDate")],
    )
    return {"incoming_id": incoming_id, **data}


def update_incoming_property(incoming_id: int, data: dict[str, Any]) -> dict[str, Any]:
    execute("UPDATE tbl_property_incoming SET item_status = %s, description = %s WHERE incoming_id = %s", [data["itemStatus"], data.get("remarks"), incoming_id])
    return {"incoming_id": incoming_id, **data}


def properties(status: str | None) -> list[dict[str, Any]]:
    where = "1=1"
    if status == "unassigned":
        where = "custodian IS NULL"
    elif status == "assigned":
        where = "custodian IS NOT NULL"
    elif status == "disposal":
        where = "item_condition = 'Unserviceable' OR item_status = 'Disposed'"
    return query(
        f"""
        SELECT property_id, property_no AS stock_no, property_no, item_name,
               custodian AS employee_id, custodian, office_id, item_condition, item_status, parent_property_id
        FROM tbl_property
        WHERE {where}
        ORDER BY COALESCE(parent_property_id, property_id) ASC, parent_property_id IS NOT NULL ASC, property_id ASC
        """
    )


def update_property(prop_id: int, data: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT property_id, parent_property_id, custodian, end_user, office_id, item_condition, item_status FROM tbl_property WHERE property_id = %s LIMIT 1 FOR UPDATE",
                [prop_id],
            )
            current = cur.fetchone()
        if not current:
            raise ApiError(404, f"Property '{prop_id}' not found.")
        root_id = current.get("parent_property_id") or current["property_id"]
        with conn.cursor() as cur:
            cur.execute(
                "SELECT property_id, parent_property_id, custodian, end_user, office_id, item_condition, item_status FROM tbl_property WHERE property_id = %s OR parent_property_id = %s ORDER BY property_id ASC FOR UPDATE",
                [root_id, root_id],
            )
            group_rows = cur.fetchall()
        next_custodian = data.get("custodianId", data.get("employeeId", current.get("custodian")))
        next_end_user = data.get("endUserId", current.get("end_user"))
        next_office = data.get("officeId", current.get("office_id"))
        next_condition = data.get("itemCondition") or current.get("item_condition")
        next_status = data.get("itemStatus") or current.get("item_status")
        movement = "UPDATED"
        if current.get("item_status") != "Disposed" and data.get("itemStatus") == "Disposed":
            movement = "DISPOSED"
            next_status = "Disposed"
        elif (current.get("custodian") != next_custodian) or (current.get("office_id") != next_office):
            if current.get("custodian") is None and next_custodian is not None:
                movement = "ASSIGNED"
                next_status = data.get("itemStatus") or "Assigned"
            elif current.get("custodian") is not None and next_custodian is None:
                movement = "RETURNED"
                next_status = data.get("itemStatus") or "Returned"
            else:
                movement = "TRANSFERRED"
                next_status = data.get("itemStatus") or ("Assigned" if next_custodian else current.get("item_status"))
        elif current.get("item_condition") != next_condition:
            movement = "REPAIRED" if current.get("item_condition") == "Unserviceable" and next_condition == "Serviceable" else "UPDATED"
        target_ids = [row["property_id"] for row in group_rows] if current.get("parent_property_id") is None else [current["property_id"]]
        placeholders = ", ".join(["%s"] * len(target_ids))
        execute_in(conn, f"UPDATE tbl_property SET custodian = %s, end_user = %s, office_id = %s, item_condition = %s, item_status = %s WHERE property_id IN ({placeholders})", [next_custodian, next_end_user, next_office, next_condition, next_status, *target_ids])
        ref_type = {"ASSIGNED": "PAR", "TRANSFERRED": "TRANSFER", "RETURNED": "RETURN", "DISPOSED": "DISPOSAL"}.get(movement, "ADJUSTMENT")
        for row in group_rows:
            if row["property_id"] not in target_ids:
                continue
            insert_property_movement(conn, {"propertyId": row["property_id"], "parentPropertyId": row.get("parent_property_id"), "transactionType": movement, "referenceType": ref_type, "referenceNo": data.get("referenceNo"), "fromCustodian": row.get("custodian"), "toCustodian": next_custodian, "fromOfficeId": row.get("office_id"), "toOfficeId": next_office, "previousCondition": row.get("item_condition"), "newCondition": next_condition, "previousStatus": row.get("item_status"), "newStatus": next_status, "remarks": data.get("remarks"), "createdBy": user_id})
    return {"property_id": prop_id, **data}


def delete_property(prop_id: int) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT property_id, parent_property_id FROM tbl_property WHERE property_id = %s LIMIT 1 FOR UPDATE", [prop_id])
            current = cur.fetchone()
        if not current:
            return
        if current.get("parent_property_id") is None:
            with conn.cursor() as cur:
                cur.execute("SELECT property_id FROM tbl_property WHERE property_id = %s OR parent_property_id = %s", [prop_id, prop_id])
                ids = [row["property_id"] for row in cur.fetchall()]
            if ids:
                placeholders = ", ".join(["%s"] * len(ids))
                execute_in(conn, f"DELETE FROM tbl_property_movements WHERE property_id IN ({placeholders})", ids)
            execute_in(conn, "DELETE FROM tbl_property WHERE parent_property_id = %s", [prop_id])
            execute_in(conn, "DELETE FROM tbl_property WHERE property_id = %s", [prop_id])
        else:
            execute_in(conn, "DELETE FROM tbl_property_movements WHERE property_id = %s", [prop_id])
            execute_in(conn, "DELETE FROM tbl_property WHERE property_id = %s", [prop_id])


def property_history(prop_id: int) -> list[dict[str, Any]]:
    rows = query("SELECT property_id, parent_property_id, item_name FROM tbl_property WHERE property_id = %s LIMIT 1", [prop_id])
    if not rows:
        raise ApiError(404, f"Property '{prop_id}' not found.")
    root_id = rows[0].get("parent_property_id") or rows[0]["property_id"]
    return query(
        """
        SELECT m.movement_id, m.property_id, m.parent_property_id, p.property_no, p.item_name,
               component_details.item_details, m.transaction_type, m.reference_type, m.reference_no,
               m.previous_condition, m.new_condition, m.previous_status, m.new_status, m.remarks,
               m.transaction_date, u.full_name AS created_by_name
        FROM tbl_property_movements m
        INNER JOIN tbl_property p ON p.property_id = m.property_id
        LEFT JOIN (
          SELECT parent_property_id,
                 GROUP_CONCAT(CONCAT(item_name, ' (', property_no, ')') ORDER BY property_id SEPARATOR ', ') AS item_details
          FROM tbl_property
          WHERE parent_property_id IS NOT NULL
          GROUP BY parent_property_id
        ) component_details ON component_details.parent_property_id = p.property_id
        LEFT JOIN tbl_user u ON u.user_id = m.created_by
        WHERE m.property_id = %s
        ORDER BY m.transaction_date DESC, m.movement_id DESC
        """,
        [root_id],
    )

