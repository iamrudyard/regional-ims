from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable

import pymysql
from pymysql.cursors import DictCursor

from app.core import config


def get_connection():
    return pymysql.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME,
        cursorclass=DictCursor,
        autocommit=False,
        charset="utf8mb4",
    )


@contextmanager
def transaction():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query(sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, list(params or []))
            rows = cur.fetchall()
        conn.commit()
    return list(rows)


def execute(sql: str, params: Iterable[Any] | None = None) -> int:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, list(params or []))
            return int(cur.lastrowid or 0)


def execute_in(conn, sql: str, params: Iterable[Any] | None = None) -> int:
    with conn.cursor() as cur:
        cur.execute(sql, list(params or []))
        return int(cur.lastrowid or 0)


def table_exists(table_name: str) -> bool:
    rows = query(
        """
        SELECT COUNT(*) AS total
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s
        """,
        [table_name],
    )
    return int(rows[0]["total"] or 0) > 0


def column_exists(table_name: str, column_name: str) -> bool:
    rows = query(
        """
        SELECT COUNT(*) AS total
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s
        """,
        [table_name, column_name],
    )
    return int(rows[0]["total"] or 0) > 0


def json_ready(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return [json_ready(item) for item in value]
    if isinstance(value, dict):
        return {key: json_ready(item) for key, item in value.items()}
    return value
