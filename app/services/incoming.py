"""Receiving: PO -> received logs -> supplies/property posting and log views."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.database import execute_in, query, transaction
from app.core.errors import ApiError
from app.services._helpers import (
    extract_invoice,
    invoice_remarks,
    normalize,
    normalize_type,
    receive_values,
    strip_invoice,
    supply_stock_no,
    today_iso,
    whole,
)
from app.services.catalog import find_stock_by_no
from app.services.properties import insert_property_movement, insert_property_record
from app.services.purchase_orders import (
    po_header,
    po_numbers_by_ids,
    resolve_po_id,
    resolve_supplier_id,
    supplier_names_by_po,
)
from app.services.supplies import (
    find_supply_by_name,
    insert_supply_inventory,
    insert_supply_movement,
    update_supply_inventory,
)


SUPPLY_PO_TYPES = {
    "officesupplies",
    "janitorial",
    "maintenance",
    "healthcare",
    "electricalsupplies",
    "subscription",
    "pettycash",
    "construction",
}
PROPERTY_PO_TYPES = {
    "itequipment",
    "spareparts",
    "furniturefixture",
    "appliances",
    "officeequipment",
    "motorvehicle",
}
def target_table(item_type: str | None, source_type: str | None) -> str:
    item = normalize(item_type)
    if item == "property":
        return "property"
    if item in ("common", "consumable", "consumables"):
        return "supplies"
    source = normalize_type(source_type)
    if not source or source in SUPPLY_PO_TYPES:
        return "supplies"
    if source in PROPERTY_PO_TYPES:
        return "property"
    raise ApiError(400, f"Unsupported PO item Type '{source_type or ''}'")


def assert_serials_unused(conn, serials: list[str]) -> None:
    """Reject serial numbers that already exist on any property record."""
    clean = sorted({(s or "").strip().lower() for s in serials if (s or "").strip()})
    if not clean:
        return
    placeholders = ", ".join(["%s"] * len(clean))
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT DISTINCT serial_no FROM tbl_property WHERE LOWER(TRIM(serial_no)) IN ({placeholders})",
            clean,
        )
        existing = [row["serial_no"] for row in cur.fetchall()]
    if existing:
        raise ApiError(
            409,
            "These serial numbers are already recorded on existing property: " + ", ".join(sorted(existing)),
        )


def batch_serials(rows: list[dict[str, Any]], set_items_by_name: dict[str, list[dict[str, Any]]]) -> list[str]:
    serials: list[str] = []
    for row in rows:
        for st in row.get("sets") or []:
            serials.append(st.get("serialNo") or st.get("serial") or "")
            for comp in st.get("components") or []:
                serials.append(comp.get("serialNo") or comp.get("serial") or "")
        if not row.get("sets"):
            components = row.get("setComponents") or set_items_by_name.get((row.get("itemName") or "").strip().lower()) or []
            for comp in components:
                serials.append(comp.get("serialNo") or "")
        for serial in row.get("serialNumbers") or []:
            serials.append(serial or "")
    return [s for s in serials if s.strip()]


def insert_receive_log(conn, data: dict[str, Any]) -> int:
    values = receive_values(data)
    return execute_in(
        conn,
        """
        INSERT INTO tbl_supplies_received_logs
        (po_id, user_id, date_received, description, item_name, po_qty, po_unit, conversion_factor,
         qty_received, unit, unit_price, po_unit_price, category_id, stock_id, inventory_type,
         remarks, posted_to_inventory, posted_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [
            data["poId"],
            data.get("userId"),
            data["dateReceived"],
            data["description"],
            data["itemName"],
            values["poQty"],
            values["poUnit"],
            values["conversionFactor"],
            values["qtyReceived"],
            values["unit"],
            values["unitPrice"],
            values["poUnitPrice"],
            data.get("categoryId"),
            data.get("stockId"),
            data["inventoryType"],
            invoice_remarks(data.get("invoiceNo"), data.get("remarks")),
            1 if data.get("postedToInventory") else 0,
            datetime.now() if data.get("postedToInventory") else None,
        ],
    )


def create_supply_batch(data: dict[str, Any], user_id: int) -> dict[str, Any]:
    effective_po_no = (data.get("poNo") or data.get("po_no") or "").strip()
    if not effective_po_no:
        raise ApiError(400, "PO No is required to post incoming items.")
    rows = data.get("rows") or []
    if not rows:
        raise ApiError(400, "At least one incoming item row is required.")

    with transaction() as conn:
        supplier_name = (data.get("supplierName") or "").strip() or None
        po_id = resolve_po_id(effective_po_no, conn, supplier_name)
        if not po_id:
            raise ApiError(400, f"PO No '{effective_po_no}' was not found in tbl_po_number.")
        header = po_header(effective_po_no, conn, supplier_name)
        supplier_id = data.get("supplierId") or resolve_supplier_id(supplier_name or (header or {}).get("supplier_name"))
        date_value = data.get("dateReceived") or today_iso()
        created_supplies = []
        created_properties = []
        property_seed = 1
        used_serials: set[str] = set()
        set_items_by_name = {
            (item.get("item_name") or "").strip().lower(): [
                {"setNumber": comp.get("set_number"), "componentName": comp.get("component_name"), "serialNo": comp.get("serial_no")}
                for comp in item.get("components", [])
            ]
            for item in data.get("items", [])
        }
        assert_serials_unused(conn, batch_serials(rows, set_items_by_name))

        for row in rows:
            target = target_table(row.get("itemType"), row.get("sourceType"))
            values = receive_values(
                {
                    "poQty": row.get("poQty"),
                    "poUnit": row.get("poUnit") or row.get("unit"),
                    "conversionFactor": 1 if target == "property" else row.get("conversionFactor"),
                    "qtyReceived": (row.get("poQty") or row.get("qty")) if target == "property" else row.get("qty"),
                    "unit": (row.get("poUnit") or row.get("unit")) if target == "property" else row.get("unit"),
                    "unitPrice": (row.get("poUnitPrice") or row.get("price")) if target == "property" else row.get("price"),
                    "poUnitPrice": row.get("poUnitPrice"),
                }
            )
            if values["poQty"] <= 0:
                raise ApiError(400, f"Invalid PO Qty for '{row.get('itemName')}'. PO Qty must be a whole number greater than zero.")
            if values["conversionFactor"] <= 0:
                raise ApiError(400, f"Invalid Conversion Factor for '{row.get('itemName')}'. It must be a whole number greater than zero.")
            if values["qtyReceived"] <= 0:
                raise ApiError(400, f"Invalid Qty Received for '{row.get('itemName')}'. Qty must be a whole number greater than zero.")

            stock_row = find_stock_by_no(conn, row.get("stockNo")) if row.get("stockNo") else None
            stock_id = row.get("stockId") or (stock_row or {}).get("stock_id")
            category_id = row.get("categoryId") or (stock_row or {}).get("category_id")
            log_id = insert_receive_log(
                conn,
                {
                    "poId": po_id,
                    "userId": user_id,
                    "dateReceived": date_value,
                    "description": row["itemName"],
                    "itemName": row["itemName"],
                    "poQty": values["poQty"],
                    "poUnit": values["poUnit"],
                    "conversionFactor": values["conversionFactor"],
                    "qtyReceived": values["qtyReceived"],
                    "unit": values["unit"],
                    "unitPrice": values["unitPrice"],
                    "poUnitPrice": values["poUnitPrice"],
                    "categoryId": category_id,
                    "stockId": stock_id,
                    "inventoryType": "Property" if target == "property" else "Consumables",
                    "invoiceNo": data.get("invoiceNo"),
                    "postedToInventory": True,
                },
            )

            if target == "property":
                sets = row.get("sets")
                if sets:
                    if len(sets) != values["qtyReceived"]:
                        raise ApiError(400, f"Configured set count for '{row['itemName']}' must match Qty Received ({values['qtyReceived']}).")
                    for set_index, st in enumerate(sets, start=1):
                        set_serial = (st.get("serialNo") or st.get("serial") or "").strip() or None
                        if set_serial:
                            key = set_serial.lower()
                            if key in used_serials:
                                raise ApiError(400, f"Duplicate serial number detected for '{row['itemName']}': '{set_serial}'.")
                            used_serials.add(key)
                        parent = insert_property_record(
                            conn,
                            {
                                "receiveLogId": log_id,
                                "propertyNoSeed": property_seed,
                                "itemName": row["itemName"],
                                "categoryId": category_id,
                                "description": f"Set {set_index} of {row['itemName']}",
                                "qty": 1,
                                "unit": values["unit"],
                                "unitCost": values["unitPrice"],
                                "serialNo": set_serial,
                                "dateReceived": date_value,
                                "invoiceNo": data.get("invoiceNo"),
                                "poId": po_id,
                            },
                        )
                        property_seed += 1
                        created_properties.append({"property_id": parent["propertyId"], "property_no": parent["propertyNo"], "item_name": row["itemName"], "qty": 1})
                        insert_property_movement(conn, {"propertyId": parent["propertyId"], "transactionType": "RECEIVED", "referenceType": "PO", "referenceNo": effective_po_no, "newCondition": "Serviceable", "newStatus": "Available", "remarks": f"Set {set_index} of {row['itemName']}", "transactionDate": date_value, "createdBy": user_id})
                        for comp in st.get("components", []):
                            name = (comp.get("name") or comp.get("componentName") or "").strip()
                            if not name:
                                raise ApiError(400, f"Missing component name for set {set_index} of '{row['itemName']}'.")
                            serial = (comp.get("serialNo") or comp.get("serial") or "").strip() or None
                            if serial:
                                key = serial.lower()
                                if key in used_serials:
                                    raise ApiError(400, f"Duplicate serial number detected for '{row['itemName']}': '{serial}'.")
                                used_serials.add(key)
                            child = insert_property_record(
                                conn,
                                {
                                    "receiveLogId": log_id,
                                    "propertyNoSeed": property_seed,
                                    "parentPropertyId": parent["propertyId"],
                                    "itemName": name,
                                    "categoryId": category_id,
                                    "description": f"Component of {row['itemName']} (Set {set_index})",
                                    "qty": 1,
                                    "unit": "Unit",
                                    "serialNo": serial,
                                    "dateReceived": date_value,
                                    "invoiceNo": data.get("invoiceNo"),
                                    "poId": po_id,
                                },
                            )
                            property_seed += 1
                            created_properties.append({"property_id": child["propertyId"], "property_no": child["propertyNo"], "item_name": name, "qty": 1})
                            insert_property_movement(conn, {"propertyId": child["propertyId"], "parentPropertyId": parent["propertyId"], "transactionType": "RECEIVED", "referenceType": "PO", "referenceNo": effective_po_no, "newCondition": "Serviceable", "newStatus": "Available", "remarks": f"Component of {row['itemName']} (Set {set_index})", "transactionDate": date_value, "createdBy": user_id})
                    continue
                components = row.get("setComponents") or set_items_by_name.get(row["itemName"].strip().lower()) or []
                if components:
                    grouped: dict[int, list[dict[str, Any]]] = {}
                    for comp in components:
                        set_no = whole(comp.get("setNumber"))
                        name = (comp.get("componentName") or "").strip()
                        if set_no <= 0 or not name:
                            raise ApiError(400, f"Missing components for '{row['itemName']}'.")
                        serial = (comp.get("serialNo") or "").strip() or None
                        if serial:
                            key = serial.lower()
                            if key in used_serials:
                                raise ApiError(400, f"Duplicate serial number detected for '{row['itemName']}': '{serial}'.")
                            used_serials.add(key)
                        grouped.setdefault(set_no, []).append({"componentName": name, "serialNo": serial})
                    if len(grouped) != values["qtyReceived"]:
                        raise ApiError(400, f"Configured set count for '{row['itemName']}' must match Qty Received ({values['qtyReceived']}).")
                    for set_no in range(1, values["qtyReceived"] + 1):
                        parent = insert_property_record(
                            conn,
                            {
                                "receiveLogId": log_id,
                                "propertyNoSeed": property_seed,
                                "itemName": row["itemName"],
                                "categoryId": category_id,
                                "description": f"Set {set_no} of {row['itemName']}",
                                "qty": 1,
                                "unit": values["unit"],
                                "unitCost": values["unitPrice"],
                                "dateReceived": date_value,
                                "invoiceNo": data.get("invoiceNo"),
                                "poId": po_id,
                            },
                        )
                        property_seed += 1
                        created_properties.append({"property_id": parent["propertyId"], "property_no": parent["propertyNo"], "item_name": row["itemName"], "qty": 1})
                        insert_property_movement(conn, {"propertyId": parent["propertyId"], "transactionType": "RECEIVED", "referenceType": "PO", "referenceNo": effective_po_no, "newCondition": "Serviceable", "newStatus": "Available", "remarks": f"Set {set_no} of {row['itemName']}", "transactionDate": date_value, "createdBy": user_id})
                        for comp in grouped.get(set_no, []):
                            child = insert_property_record(
                                conn,
                                {
                                    "receiveLogId": log_id,
                                    "propertyNoSeed": property_seed,
                                    "parentPropertyId": parent["propertyId"],
                                    "itemName": comp["componentName"],
                                    "categoryId": category_id,
                                    "description": f"Component of {row['itemName']} (Set {set_no})",
                                    "qty": 1,
                                    "unit": "Unit",
                                    "serialNo": comp["serialNo"],
                                    "dateReceived": date_value,
                                    "invoiceNo": data.get("invoiceNo"),
                                    "poId": po_id,
                                },
                            )
                            property_seed += 1
                            created_properties.append({"property_id": child["propertyId"], "property_no": child["propertyNo"], "item_name": comp["componentName"], "qty": 1})
                            insert_property_movement(conn, {"propertyId": child["propertyId"], "parentPropertyId": parent["propertyId"], "transactionType": "RECEIVED", "referenceType": "PO", "referenceNo": effective_po_no, "newCondition": "Serviceable", "newStatus": "Available", "remarks": f"Component of {row['itemName']} (Set {set_no})", "transactionDate": date_value, "createdBy": user_id})
                else:
                    serials = [item.strip() for item in row.get("serialNumbers", []) if item and item.strip()]
                    if len(serials) != values["qtyReceived"]:
                        raise ApiError(400, f"Property item '{row['itemName']}' requires exactly {values['qtyReceived']} serial number(s), but received {len(serials)}.")
                    for serial in serials:
                        key = serial.lower()
                        if key in used_serials:
                            raise ApiError(400, f"Duplicate serial number detected for '{row['itemName']}': '{serial}'.")
                        used_serials.add(key)
                        prop = insert_property_record(conn, {"receiveLogId": log_id, "propertyNoSeed": property_seed, "itemName": row["itemName"], "categoryId": category_id, "description": row["itemName"], "qty": 1, "unit": values["unit"], "unitCost": values["unitPrice"], "serialNo": serial, "dateReceived": date_value, "invoiceNo": data.get("invoiceNo"), "poId": po_id})
                        property_seed += 1
                        created_properties.append({"property_id": prop["propertyId"], "property_no": prop["propertyNo"], "item_name": row["itemName"], "qty": 1})
                        insert_property_movement(conn, {"propertyId": prop["propertyId"], "transactionType": "RECEIVED", "referenceType": "PO", "referenceNo": effective_po_no, "newCondition": "Serviceable", "newStatus": "Available", "remarks": row["itemName"], "transactionDate": date_value, "createdBy": user_id})
                continue

            supply = find_supply_by_name(conn, row["itemName"], category_id, True)
            if not supply:
                new_id = insert_supply_inventory(
                    conn,
                    {
                        "itemName": row["itemName"],
                        "description": row["itemName"],
                        "categoryId": category_id,
                        "qty": values["qtyReceived"],
                        "unit": values["unit"],
                        "price": values["unitPrice"],
                        "supplierId": supplier_id,
                        "reorderLevel": 0,
                        "isActive": 1,
                    },
                )
                supply = {"supply_id": new_id, "qty": values["qtyReceived"]}
            else:
                next_qty = int(supply.get("qty") or 0) + values["qtyReceived"]
                update_supply_inventory(
                    conn,
                    supply["supply_id"],
                    {
                        "itemName": row["itemName"],
                        "description": supply.get("description") or row["itemName"],
                        "categoryId": category_id,
                        "qty": next_qty,
                        "unit": values["unit"],
                        "price": values["unitPrice"],
                        "supplierId": supplier_id or supply.get("supplier_id"),
                        "isActive": 1,
                    },
                )
                supply["qty"] = next_qty
            insert_supply_movement(conn, {"supplyId": supply["supply_id"], "transactionType": "In", "referenceType": "PO", "referenceNo": effective_po_no, "poId": po_id, "description": row["itemName"], "itemName": row["itemName"], "qty": values["qtyReceived"], "unit": values["unit"], "unitPrice": values["unitPrice"], "balanceAfter": int(supply.get("qty") or 0), "transactionDate": date_value, "remarks": f"Posted from receive log {log_id}"})
            created_supplies.append({"supply_id": supply["supply_id"], "stock_no": supply_stock_no(supply["supply_id"]), "item_name": row["itemName"], "qty": values["qtyReceived"]})

    return {
        "createdCount": len(created_supplies) + len(created_properties),
        "suppliesCreatedCount": len(created_supplies),
        "propertiesCreatedCount": len(created_properties),
        "supplies": created_supplies,
        "properties": created_properties,
    }


def enrich_logs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    po_map = po_numbers_by_ids([row.get("po_id") for row in rows])
    supplier_map = supplier_names_by_po([po_map.get(int(row["po_id"])) for row in rows if row.get("po_id")])
    out = []
    for row in rows:
        po_no = po_map.get(int(row["po_id"])) if row.get("po_id") else None
        row = dict(row)
        row["po_no"] = po_no
        row["supplier_name"] = supplier_map.get(po_no) if po_no else None
        row["invoice_no"] = extract_invoice(row.get("remarks"))
        row["supply_id"] = None
        out.append(row)
    return out


def supply_logs(start_date: str | None, end_date: str | None, search: str | None) -> list[dict[str, Any]]:
    rows = query(
        """
        SELECT l.receive_log_id AS log_id, l.stock_id, s.stock_no, l.inventory_type AS item_type,
               l.item_name, l.category_id, c.cat_name AS category_name, l.po_qty, l.po_unit,
               l.conversion_factor, l.qty_received, l.unit, l.unit_price AS price, l.po_unit_price,
               l.po_id, l.remarks, u.full_name AS received_by_name,
               CONCAT(DATE(l.date_received), ' 00:00:00') AS date_received
        FROM tbl_supplies_received_logs l
        LEFT JOIN tbl_category_code c ON c.cat_id = l.category_id
        LEFT JOIN tbl_control_stock_no s ON s.stock_id = l.stock_id
        LEFT JOIN tbl_user u ON u.user_id = l.user_id
        WHERE l.date_received BETWEEN %s AND %s
        ORDER BY l.receive_log_id DESC
        """,
        [start_date or "1900-01-01", end_date or "2999-12-31"],
    )
    rows = enrich_logs(rows)
    term = normalize(search)
    if not term:
        return rows
    return [row for row in rows if term in normalize(" ".join(str(row.get(k) or "") for k in row.keys()))]


def supply_log_history(log_id: int) -> list[dict[str, Any]]:
    source = query("SELECT item_name, category_id, inventory_type FROM tbl_supplies_received_logs WHERE receive_log_id = %s LIMIT 1", [log_id])
    if not source:
        return []
    src = source[0]
    rows = query(
        """
        SELECT l.receive_log_id AS log_id, l.stock_id, s.stock_no, l.inventory_type AS item_type,
               l.item_name, l.category_id, c.cat_name AS category_name, l.po_qty, l.po_unit,
               l.conversion_factor, l.qty_received, l.unit, l.unit_price AS price, l.po_unit_price,
               l.po_id, l.remarks, u.full_name AS received_by_name,
               CONCAT(DATE(l.date_received), ' 00:00:00') AS date_received
        FROM tbl_supplies_received_logs l
        LEFT JOIN tbl_category_code c ON c.cat_id = l.category_id
        LEFT JOIN tbl_control_stock_no s ON s.stock_id = l.stock_id
        LEFT JOIN tbl_user u ON u.user_id = l.user_id
        WHERE LOWER(TRIM(l.item_name)) = LOWER(TRIM(%s))
          AND ((l.category_id IS NULL AND %s IS NULL) OR l.category_id = %s)
          AND l.inventory_type = %s
        ORDER BY l.receive_log_id DESC
        """,
        [src["item_name"], src.get("category_id"), src.get("category_id"), src.get("inventory_type")],
    )
    return [
        {
            "log_id": row["log_id"],
            "item_name": row["item_name"],
            "category_name": row["category_name"],
            "po_qty": row["po_qty"],
            "po_unit": row["po_unit"],
            "conversion_factor": row["conversion_factor"],
            "qty_received": row["qty_received"],
            "unit": row["unit"],
            "price": row["price"],
            "po_unit_price": row["po_unit_price"],
            "po_no": enriched["po_no"],
            "supplier_name": enriched["supplier_name"],
            "invoice_no": enriched["invoice_no"],
            "date_received": row["date_received"],
            "received_by_name": row["received_by_name"],
        }
        for row, enriched in zip(rows, enrich_logs(rows))
    ]


def update_supply_log(log_id: int, data: dict[str, Any]) -> dict[str, Any]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT receive_log_id, po_id, item_name, category_id, po_qty, po_unit, conversion_factor,
                       qty_received, unit, unit_price, po_unit_price, date_received, inventory_type, remarks
                FROM tbl_supplies_received_logs
                WHERE receive_log_id = %s
                LIMIT 1 FOR UPDATE
                """,
                [log_id],
            )
            current = cur.fetchone()
        if not current:
            raise ApiError(404, f"Supply log '{log_id}' not found.")
        if normalize(current.get("inventory_type")) == "property":
            raise ApiError(400, "Editing property incoming records is not supported.")
        next_values = receive_values(
            {
                "poQty": data.get("poQty", current.get("po_qty")),
                "poUnit": data.get("poUnit", current.get("po_unit")),
                "conversionFactor": data.get("conversionFactor", current.get("conversion_factor")),
                "qtyReceived": data.get("qtyReceived", current.get("qty_received")),
                "unit": data.get("unit", current.get("unit")),
                "unitPrice": data.get("price", current.get("unit_price")),
                "poUnitPrice": data.get("poUnitPrice", current.get("po_unit_price")),
            }
        )
        next_category = data.get("categoryId")
        next_qty = max(0, int(next_values["qtyReceived"]))
        next_date = data.get("dateReceived") or str(current["date_received"])[:10]
        source = find_supply_by_name(conn, current["item_name"], current.get("category_id"), True)
        if not source:
            raise ApiError(404, f"Supply inventory for '{current['item_name']}' could not be found.")

        same_key = normalize(current["item_name"]) == normalize(data["itemName"]) and (current.get("category_id") or None) == (next_category or None)
        if same_key:
            next_balance = max(0, int(source.get("qty") or 0) - int(current.get("qty_received") or 0) + next_qty)
            execute_in(conn, "UPDATE tbl_supplies SET item_name = %s, description = %s, category_id = %s, qty = %s, unit = %s, price = %s, is_active = %s WHERE supply_id = %s", [data["itemName"], source.get("description") or data["itemName"], next_category, next_balance, next_values["unit"], next_values["unitPrice"], 1 if next_balance > 0 else source.get("is_active", 1), source["supply_id"]])
            qty_delta = next_qty - int(current.get("qty_received") or 0)
            if qty_delta:
                insert_supply_movement(conn, {"supplyId": source["supply_id"], "transactionType": "Adjustment", "referenceType": "Adjustment", "referenceNo": f"RCV-{log_id}", "poId": current.get("po_id"), "description": data["itemName"], "itemName": data["itemName"], "qty": qty_delta, "unit": next_values["unit"], "unitPrice": next_values["unitPrice"], "balanceAfter": next_balance, "transactionDate": next_date, "remarks": f"Incoming log {log_id} updated"})
        else:
            source_balance = max(0, int(source.get("qty") or 0) - int(current.get("qty_received") or 0))
            execute_in(conn, "UPDATE tbl_supplies SET qty = %s, is_active = %s WHERE supply_id = %s", [source_balance, 1 if source_balance > 0 else 0, source["supply_id"]])
            insert_supply_movement(conn, {"supplyId": source["supply_id"], "transactionType": "Adjustment", "referenceType": "Adjustment", "referenceNo": f"RCV-{log_id}", "poId": current.get("po_id"), "description": current["item_name"], "itemName": current["item_name"], "qty": -int(current.get("qty_received") or 0), "unit": current.get("unit"), "unitPrice": current.get("unit_price"), "balanceAfter": source_balance, "transactionDate": next_date, "remarks": f"Incoming log {log_id} moved to another item"})
            target = find_supply_by_name(conn, data["itemName"], next_category, True)
            if not target:
                target_id = insert_supply_inventory(
                    conn,
                    {
                        "itemName": data["itemName"],
                        "description": data["itemName"],
                        "categoryId": next_category,
                        "qty": next_qty,
                        "unit": next_values["unit"],
                        "price": next_values["unitPrice"],
                        "supplierId": source.get("supplier_id"),
                        "reorderLevel": 0,
                        "isActive": 1,
                    },
                )
                target = {"supply_id": target_id, "qty": next_qty}
            else:
                target["qty"] = int(target.get("qty") or 0) + next_qty
                update_supply_inventory(
                    conn,
                    target["supply_id"],
                    {
                        "itemName": data["itemName"],
                        "description": target.get("description") or data["itemName"],
                        "categoryId": next_category,
                        "qty": target["qty"],
                        "unit": next_values["unit"],
                        "price": next_values["unitPrice"],
                        "supplierId": target.get("supplier_id") or source.get("supplier_id"),
                        "isActive": 1,
                    },
                )
            insert_supply_movement(conn, {"supplyId": target["supply_id"], "transactionType": "Adjustment", "referenceType": "Adjustment", "referenceNo": f"RCV-{log_id}", "poId": current.get("po_id"), "description": data["itemName"], "itemName": data["itemName"], "qty": next_qty, "unit": next_values["unit"], "unitPrice": next_values["unitPrice"], "balanceAfter": int(target.get("qty") or 0), "transactionDate": next_date, "remarks": f"Incoming log {log_id} moved from another item"})

        execute_in(
            conn,
            """
            UPDATE tbl_supplies_received_logs
            SET date_received = %s, description = %s, item_name = %s, po_qty = %s, po_unit = %s,
                conversion_factor = %s, qty_received = %s, unit = %s, unit_price = %s,
                po_unit_price = %s, category_id = %s, remarks = %s, updated_at = CURRENT_TIMESTAMP
            WHERE receive_log_id = %s
            """,
            [next_date, data["itemName"], data["itemName"], next_values["poQty"], next_values["poUnit"], next_values["conversionFactor"], next_qty, next_values["unit"], next_values["unitPrice"], next_values["poUnitPrice"], next_category, invoice_remarks(data.get("invoiceNo"), strip_invoice(current.get("remarks"))), log_id],
        )
    return {"log_id": log_id}


def delete_supply_log(log_id: int) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT receive_log_id, po_id, item_name, category_id, qty_received, unit, unit_price, inventory_type FROM tbl_supplies_received_logs WHERE receive_log_id = %s LIMIT 1 FOR UPDATE",
                [log_id],
            )
            current = cur.fetchone()
        if not current:
            return
        if normalize(current.get("inventory_type")) == "property":
            raise ApiError(400, "Deleting property incoming records is not supported.")
        supply = find_supply_by_name(conn, current["item_name"], current.get("category_id"), True)
        if supply:
            next_balance = max(0, int(supply.get("qty") or 0) - int(current.get("qty_received") or 0))
            execute_in(conn, "UPDATE tbl_supplies SET qty = %s, is_active = %s WHERE supply_id = %s", [next_balance, 1 if next_balance > 0 else 0, supply["supply_id"]])
            insert_supply_movement(conn, {"supplyId": supply["supply_id"], "transactionType": "Adjustment", "referenceType": "Adjustment", "referenceNo": f"RCV-{log_id}", "poId": current.get("po_id"), "description": current["item_name"], "itemName": current["item_name"], "qty": -int(current.get("qty_received") or 0), "unit": current.get("unit"), "unitPrice": current.get("unit_price"), "balanceAfter": next_balance, "remarks": f"Incoming log {log_id} deleted"})
        execute_in(conn, "DELETE FROM tbl_supplies_received_logs WHERE receive_log_id = %s", [log_id])


