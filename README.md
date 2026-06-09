# Regional IMS — Desktop (PySide6)

Inventory Management System desktop app, organized as a single layered `app/`
package. The GUI is built with **PySide6 (Qt)** and talks to a MySQL/XAMPP
database (`ims_db`).

## Architecture

The app is split into three layers inside one package — UI never touches the
database directly, and business logic never imports Qt:

| Layer | Location | Responsibility |
|-------|----------|----------------|
| `app/ui/` | PySide6 | Login, main window, 8 tabs, incoming dialog, widgets |
| `app/services/` | pure Python | Business logic, one module per domain |
| `app/core/` | pure Python | Config, database access, password security, errors |
| `database/` | SQL | Base schema + incremental `alter_*.sql` migrations |

The UI imports the service **facade** (`from app import services`) and calls
`services.<name>(...)`; the facade re-exports each domain module's public API.

## Project layout

```
app/
  main.py                   # entry point: QApplication, DB boot, login -> main
  core/
    config.py               # DB credentials + bootstrap admin
    database.py             # PyMySQL connection, transaction(), query/execute
    security.py             # bcrypt hash/verify
    errors.py               # ApiError
  services/
    __init__.py             # facade: re-exports the public API as services.*
    _helpers.py             # pure shared helpers (normalize, receive_values, …)
    auth.py                 # login, register, ensure_admin_user
    catalog.py              # categories + control stock numbers
    directory.py            # employees, users, offices
    supplies.py             # supply inventory, movements, CRUD
    properties.py           # property records, movements, CRUD
    purchase_orders.py      # PO lookups (tbl_po_number / views_purchase_order)
    incoming.py             # PO -> received logs -> supplies/property posting
    requisitions.py         # RIS + PTR slips, request logs
    reports.py              # RIS / PTR / PAR report queries
    dashboard.py            # dashboard aggregates
  ui/
    theme.py constants.py settings.py utils.py lookups.py
    widgets/data_table.py   # reusable read-only table (set_rows / selected_row)
    views/login_dialog.py views/main_window.py
    tabs/<dashboard|incoming|supplies|categories|employees|property|reports|users>_tab.py
    dialogs/incoming_dialog.py
```

## Requirements

- Python 3.10–3.14
- MySQL running (XAMPP) with the `ims_db` database

Install dependencies once:

```powershell
python -m pip install -r requirements.txt
```

## Database

The app connects using `app/core/config.py`. XAMPP defaults:

- Host `127.0.0.1`, Port `3306`, User `root`, empty password, DB `ims_db`

> **Note:** `database/schema.sql` is the original base schema. The live database
> the services layer expects also includes the `alter_*.sql` migrations plus
> the operational tables (`tbl_po_number`, `tbl_supply_movements`,
> `tbl_property_movements`) that already exist in your working `ims_db`. Since
> this build reuses your existing database, no schema changes are required.

## Run

1. Start MySQL in XAMPP.
2. Launch the app:

```powershell
python -m app.main
```

## Login

Default bootstrap admin (auto-created on first run):

- Username: `admin`
- Password: `Rictu@dilg10`

## Modules

- **Dashboard** — supplies value, unassigned property, low stock, RIS count.
- **Incoming** — received-log history; *Add Incoming* opens the PO dialog.
- **Supplies** — searchable inventory; issue a selected item via RIS
  (employee/office pickers).
- **Categories** — add categories and stock numbers.
- **Employees** — add employees (office picker) and browse the directory.
- **Property** — update custodian/office/status/condition or delete records.
- **Reports** — RIS / PTR / PAR tables with a date range.
- **Users** *(Admin only)* — manage application users.

## Notes on the rebuild

- Scope: faithful port of the Tkinter modules **plus UX polish** — raw numeric
  ID fields were replaced with dropdowns (employees, offices, categories, stock
  numbers), tables gained sorting/search, and forms use native Qt inputs.
- The business logic was reorganized from a single 1,474-line `services.py` god
  module into per-domain modules under `app/services/` (functions moved
  verbatim, verified with `pyflakes` + import smoke tests).
- The legacy Flask REST API and JWT request-auth were dropped (the desktop app
  never used them), removing the Flask / Flask-Cors / PyJWT dependencies.
- The Windows-only PDF e-signing modules from the old build were **not** ported
  (they were partially wired and out of scope for this pass).
