"""Service-layer facade.

Re-exports the public business-logic functions from the domain modules so call
sites can simply use ``services.<name>(...)`` regardless of which module a
function lives in.
"""
from __future__ import annotations

from app.services.auth import ensure_admin_user, login, register_user
from app.services.catalog import (
    categories,
    create_category,
    create_stock_number,
    find_stock_by_no,
    stock_numbers,
    update_category,
)
from app.services.dashboard import dashboard_summary
from app.services.directory import (
    create_employee,
    create_user,
    employees,
    offices,
    update_employee,
    update_user,
    update_user_password,
    users,
)
from app.services.incoming import (
    create_supply_batch,
    delete_supply_log,
    supply_log_history,
    supply_logs,
    update_supply_log,
)
from app.services.properties import (
    create_incoming_property,
    delete_property,
    incoming_properties,
    properties,
    property_history,
    update_incoming_property,
    update_property,
)
from app.services.purchase_orders import po_suppliers, purchase_order
from app.services.reports import report_par, report_ptr, report_ris
from app.services.requisitions import (
    create_ptr,
    create_ris,
    ptr_rows,
    request_logs,
    ris_rows,
)
from app.services.supplies import (
    create_supply,
    delete_supply,
    supplies,
    update_supply,
)

__all__ = [
    # auth
    "ensure_admin_user", "login", "register_user",
    # catalog
    "categories", "create_category", "update_category",
    "stock_numbers", "create_stock_number", "find_stock_by_no",
    # directory
    "employees", "create_employee", "update_employee",
    "users", "create_user", "update_user", "update_user_password", "offices",
    # supplies
    "supplies", "create_supply", "update_supply", "delete_supply",
    # purchase orders
    "purchase_order", "po_suppliers",
    # incoming
    "create_supply_batch", "supply_logs", "supply_log_history",
    "update_supply_log", "delete_supply_log",
    # properties
    "incoming_properties", "create_incoming_property", "update_incoming_property",
    "properties", "update_property", "delete_property", "property_history",
    # requisitions
    "create_ris", "ris_rows", "create_ptr", "ptr_rows", "request_logs",
    # reports
    "report_ris", "report_ptr", "report_par",
    # dashboard
    "dashboard_summary",
]
