from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def settings_path() -> Path:
    app_data = os.getenv("APPDATA")
    if app_data:
        return Path(app_data) / "IMS Desktop" / "settings.json"
    return Path.home() / ".ims_desktop_settings.json"


def load_settings() -> dict[str, Any]:
    path = settings_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(settings: dict[str, Any]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def load_login_preferences() -> tuple[str, bool]:
    settings = load_settings()
    login = settings.get("login")
    if not isinstance(login, dict):
        return "admin", False
    remember = bool(login.get("remember_username"))
    username = str(login.get("username") or "").strip()
    return (username or "admin", remember)


def save_login_preferences(username: str, remember_username: bool) -> None:
    settings = load_settings()
    settings["login"] = {
        "remember_username": remember_username,
        "username": username.strip() if remember_username else "",
    }
    save_settings(settings)
