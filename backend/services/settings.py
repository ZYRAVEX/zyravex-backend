"""Small key/value settings store (table app_settings) with a short read cache."""

import sqlite3
import time
from contextlib import closing

from backend.database.init_db import DB_PATH
from backend.database.migrate_platform import DEFAULT_MAINTENANCE_MESSAGE

CACHE_SECONDS = 2.0  # other workers notice a change within this long
_cache: dict = {"at": 0.0, "value": None}


def _read_maintenance() -> dict:
    try:
        with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)) as db:
            rows = dict(db.execute(
                "SELECT key, value FROM app_settings WHERE key LIKE 'maintenance_%'"
            ).fetchall())
    except sqlite3.Error:
        rows = {}  # table missing before the first migration: not in maintenance
    return {
        "enabled": rows.get("maintenance_enabled") == "1",
        "message": rows.get("maintenance_message") or DEFAULT_MAINTENANCE_MESSAGE,
        "updated_at": int(rows.get("maintenance_updated_at") or 0),
    }


def maintenance_state(fresh: bool = False) -> dict:
    now = time.monotonic()
    if fresh or _cache["value"] is None or now - _cache["at"] > CACHE_SECONDS:
        _cache["value"] = _read_maintenance()
        _cache["at"] = now
    return _cache["value"]


def set_maintenance(enabled: bool, message: str, admin_id: int) -> dict:
    stamp = int(time.time())
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        with db:
            for key, value in (
                ("maintenance_enabled", "1" if enabled else "0"),
                ("maintenance_message", message),
                ("maintenance_updated_at", str(stamp)),
                ("maintenance_updated_by", str(admin_id)),
            ):
                db.execute(
                    """
                    INSERT INTO app_settings(key, value, updated_at) VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                    """,
                    (key, value, stamp),
                )
    return maintenance_state(fresh=True)
