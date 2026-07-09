"""Pure, dependency-free helpers shared across the service modules."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any


def normalize(value: Any) -> str:
    return str(value or "").strip().lower()


def normalize_type(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", normalize(value))


def round_money(value: float) -> float:
    return round(float(value or 0), 2)


def whole(value: Any, fallback: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return fallback


def today_iso() -> str:
    return date.today().isoformat()


def supply_stock_no(supply_id: int) -> str:
    return f"SUP-{supply_id:06d}"


def property_no(seed: int) -> str:
    return f"PROP-{datetime.now():%Y%m%d}-{seed:06d}"


def invoice_remarks(invoice_no: str | None, remarks: str | None = None) -> str | None:
    parts = []
    if invoice_no and invoice_no.strip():
        parts.append(f"Invoice No: {invoice_no.strip()}")
    if remarks and remarks.strip():
        parts.append(remarks.strip())
    return "\n".join(parts) if parts else None


def extract_invoice(remarks: str | None) -> str | None:
    match = re.search(r"(?:^|\n)Invoice No:\s*(.+?)(?:\n|$)", remarks or "", re.I)
    return match.group(1).strip() if match else None


def strip_invoice(remarks: str | None) -> str | None:
    """Remove the 'Invoice No: ...' line, keeping any free-text remarks."""
    cleaned = re.sub(r"(?:^|\n)Invoice No:[^\n]*", "", remarks or "", flags=re.I).strip()
    return cleaned or None


def receive_values(input_data: dict[str, Any]) -> dict[str, Any]:
    conversion_factor = max(1, whole(input_data.get("conversionFactor"), 1))
    po_qty_candidate = whole(input_data.get("poQty"))
    qty_received_candidate = whole(input_data.get("qtyReceived"))
    po_qty = po_qty_candidate if po_qty_candidate > 0 else max(0, qty_received_candidate)
    qty_received = po_qty * conversion_factor if po_qty_candidate > 0 else max(0, qty_received_candidate)
    po_unit_price = (
        float(input_data.get("poUnitPrice") or 0)
        if float(input_data.get("poUnitPrice") or 0) > 0
        else round_money(float(input_data.get("unitPrice") or 0) * conversion_factor)
    )
    unit_price = round_money(po_unit_price / conversion_factor) if conversion_factor else round_money(input_data.get("unitPrice") or 0)
    return {
        "poQty": po_qty,
        "poUnit": (input_data.get("poUnit") or "").strip() or None,
        "conversionFactor": conversion_factor,
        "qtyReceived": qty_received,
        "unit": (input_data.get("unit") or input_data.get("poUnit") or "").strip() or None,
        "unitPrice": unit_price,
        "poUnitPrice": po_unit_price,
    }


def pad_sequence(value: int) -> str:
    return str(value).zfill(3)


