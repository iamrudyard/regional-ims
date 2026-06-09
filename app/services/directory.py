"""Employees, application users, and offices."""
from __future__ import annotations

from typing import Any

from app.core.database import column_exists, execute, query
from app.core.errors import ApiError
from app.core.security import hash_password


def employees() -> list[dict[str, Any]]:
    has_parent = column_exists("tbl_office_code", "parent_id")
    if has_parent:
        return query(
            """
            SELECT e.employee_id, e.employee_no, e.full_name, e.office_id,
                   CASE WHEN o.parent_id IS NULL THEN o.id ELSE p.id END AS parent_office_id,
                   CASE WHEN o.parent_id IS NULL THEN NULL ELSE o.id END AS sub_office_id,
                   CASE WHEN o.parent_id IS NULL THEN o.office_fou ELSE p.office_fou END AS office_name,
                   CASE WHEN o.parent_id IS NULL THEN NULL ELSE o.office_fou END AS sub_office,
                   e.position, COALESCE(e.status, 'Active') AS status
            FROM tbl_employee e
            LEFT JOIN tbl_office_code o ON o.id = e.office_id
            LEFT JOIN tbl_office_code p ON p.id = o.parent_id
            ORDER BY e.full_name ASC
            """
        )
    return query(
        """
        SELECT e.employee_id, e.employee_no, e.full_name, e.office_id,
               o.id AS parent_office_id, NULL AS sub_office_id,
               o.office_fou AS office_name, NULL AS sub_office,
               e.position, COALESCE(e.status, 'Active') AS status
        FROM tbl_employee e
        LEFT JOIN tbl_office_code o ON o.id = e.office_id
        ORDER BY e.full_name ASC
        """
    )


def create_employee(data: dict[str, Any]) -> dict[str, Any]:
    employee_id = execute(
        """
        INSERT INTO tbl_employee (employee_no, full_name, office_id, position, status)
        VALUES (%s, %s, %s, %s, %s)
        """,
        [data["employeeNo"], data["fullName"], data.get("officeId"), data.get("position"), data.get("status") or "Active"],
    )
    return {"employee_id": employee_id, **data}


def update_employee(employee_id: int, data: dict[str, Any]) -> dict[str, Any]:
    execute(
        """
        UPDATE tbl_employee
        SET employee_no = %s, full_name = %s, office_id = %s, position = %s, status = %s
        WHERE employee_id = %s
        """,
        [data["employeeNo"], data["fullName"], data.get("officeId"), data.get("position"), data.get("status") or "Active", employee_id],
    )
    return {"employee_id": employee_id, **data}


def users() -> list[dict[str, Any]]:
    return query(
        """
        SELECT user_id, full_name, username, COALESCE(role, 'User') AS role, position, COALESCE(status, 'Active') AS status
        FROM tbl_user
        ORDER BY full_name ASC
        """
    )


def create_user(data: dict[str, Any]) -> dict[str, Any]:
    if query("SELECT user_id FROM tbl_user WHERE username = %s LIMIT 1", [data["username"]]):
        raise ApiError(409, "Username already exists")
    user_id = execute(
        """
        INSERT INTO tbl_user (full_name, username, password_hash, role, position, status)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        [
            data["fullName"],
            data["username"],
            hash_password(data["password"]),
            data.get("role") or "User",
            data.get("position"),
            data.get("status") or "Active",
        ],
    )
    return {
        "user_id": user_id,
        "full_name": data["fullName"],
        "username": data["username"],
        "role": data.get("role") or "User",
        "position": data.get("position"),
        "status": data.get("status") or "Active",
    }


def update_user(user_id: int, data: dict[str, Any]) -> dict[str, Any]:
    if query("SELECT user_id FROM tbl_user WHERE username = %s AND user_id <> %s LIMIT 1", [data["username"], user_id]):
        raise ApiError(409, "Username already exists")
    execute(
        """
        UPDATE tbl_user
        SET full_name = %s, username = %s, role = %s, position = %s, status = %s
        WHERE user_id = %s
        """,
        [data["fullName"], data["username"], data.get("role") or "User", data.get("position"), data.get("status") or "Active", user_id],
    )
    return {
        "user_id": user_id,
        "full_name": data["fullName"],
        "username": data["username"],
        "role": data.get("role") or "User",
        "position": data.get("position"),
        "status": data.get("status") or "Active",
    }


def update_user_password(user_id: int, password: str) -> None:
    execute("UPDATE tbl_user SET password_hash = %s WHERE user_id = %s", [hash_password(password), user_id])




def offices() -> list[dict[str, Any]]:
    return query("SELECT id, office_fou FROM tbl_office_code ORDER BY office_fou ASC")
