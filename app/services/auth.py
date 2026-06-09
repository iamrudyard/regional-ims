"""Authentication and bootstrap admin provisioning."""
from __future__ import annotations

from typing import Any

from app.core import config
from app.core.database import execute, query
from app.core.errors import ApiError
from app.core.security import check_password, hash_password


def login(username: str, password: str) -> dict[str, Any]:
    rows = query(
        """
        SELECT user_id, full_name, username, password_hash, COALESCE(role, 'User') AS role
        FROM tbl_user
        WHERE username = %s AND COALESCE(status, 'Active') = 'Active'
        LIMIT 1
        """,
        [username],
    )
    if not rows or not check_password(password, rows[0]["password_hash"]):
        raise ApiError(401, "Invalid username or password")
    user = rows[0]
    return {
        "user": {
            "userId": user["user_id"],
            "fullName": user["full_name"],
            "role": user["role"] or "User",
        },
    }


def register_user(data: dict[str, Any]) -> dict[str, Any]:
    if query("SELECT user_id FROM tbl_user WHERE username = %s LIMIT 1", [data["username"]]):
        raise ApiError(409, "Username already exists")
    user_id = execute(
        """
        INSERT INTO tbl_user (full_name, username, password_hash, role, position, status)
        VALUES (%s, %s, %s, %s, %s, 'Active')
        """,
        [
            data["fullName"],
            data["username"],
            hash_password(data["password"]),
            data.get("role") or "User",
            data.get("position"),
        ],
    )
    return {
        "userId": user_id,
        "fullName": data["fullName"],
        "username": data["username"],
        "role": data.get("role") or "User",
    }


def ensure_admin_user() -> int:
    """Create the bootstrap admin if it does not already exist."""
    if not config.BOOTSTRAP_ADMIN_ON_START:
        return 0
    rows = query(
        "SELECT user_id FROM tbl_user WHERE username = %s LIMIT 1",
        [config.BOOTSTRAP_ADMIN_USERNAME],
    )
    if rows:
        return int(rows[0]["user_id"])
    return execute(
        """
        INSERT INTO tbl_user (full_name, username, password_hash, role, status)
        VALUES (%s, %s, %s, %s, 'Active')
        """,
        [
            config.BOOTSTRAP_ADMIN_FULL_NAME,
            config.BOOTSTRAP_ADMIN_USERNAME,
            hash_password(config.BOOTSTRAP_ADMIN_PASSWORD),
            config.BOOTSTRAP_ADMIN_ROLE,
        ],
    )
