"""Mount the Zyravex PWA and publish owner-scoped operational diagnostics."""

import hashlib
import secrets
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from backend.api.device_workflow import AdminOnly, RecordId, SignedIn, connection
from backend.database.init_db import DB_PATH

router = APIRouter(tags=["Zyravex web app"])
START = time.monotonic()
WEB_ROOT = Path(__file__).resolve().parents[1] / "webapp"
HEARTBEAT_TIMEOUT = 120


def install(app):
    app.include_router(router)
    app.mount("/app", StaticFiles(directory=WEB_ROOT, html=True), name="zyravex-webapp")


def migrate():
    with connection(write=True) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS dashboard_device_health (
                device_id INTEGER PRIMARY KEY REFERENCES factory_devices(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL,
                last_seen INTEGER,
                battery INTEGER,
                firmware TEXT
            )
        """)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@router.get("/admin/monitoring/server", dependencies=AdminOnly)
def server_health(response: Response):
    response.headers["Cache-Control"] = "no-store"
    start = time.monotonic()
    try:
        with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.execute("SELECT COUNT(*) FROM sqlite_schema").fetchone()
        database = "reachable"
    except sqlite3.Error:
        database = "unavailable"
    usage = shutil.disk_usage(DB_PATH.parent)
    return {
        "status": "healthy" if database == "reachable" else "degraded",
        "database": database,
        "database_check_ms": round((time.monotonic() - start) * 1000, 1),
        "uptime_seconds": int(time.monotonic() - START),
        "disk_free_bytes": usage.free,
        "disk_total_bytes": usage.total,
        "checked_at": int(time.time()),
    }


def health_rows(db, owner_id=None):
    joins = ""
    if owner_id is not None:
        joins = "JOIN consumer_camera_claims AS claims ON claims.device_id=d.id AND claims.owner_id=?"
    now = int(time.time())
    return [
        {
            **dict(row),
            "health": "awaiting telemetry" if row["last_seen"] is None
            else "online" if now - row["last_seen"] <= HEARTBEAT_TIMEOUT else "offline",
        }
        for row in db.execute(f"""
            SELECT d.id, d.serial_number, d.model_code, d.status,
                   h.last_seen, h.battery, h.firmware
            FROM factory_devices AS d
            {joins}
            LEFT JOIN dashboard_device_health AS h ON h.device_id=d.id
            ORDER BY d.id DESC
        """, () if owner_id is None else (owner_id,))
    ]


@router.get("/admin/monitoring/devices", dependencies=AdminOnly)
def fleet_health(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with connection() as db:
        return health_rows(db)


@router.get("/consumer/dashboard/device-health")
def owned_health(actor: SignedIn, response: Response):
    if actor["role"] != "consumer":
        raise HTTPException(403, "A consumer account is required.")
    response.headers["Cache-Control"] = "no-store"
    with connection() as db:
        return health_rows(db, actor["id"])


@router.post("/admin/monitoring/devices/{device_id}/heartbeat-token", dependencies=AdminOnly)
def issue_heartbeat_token(device_id: RecordId, response: Response):
    token = secrets.token_urlsafe(32)
    response.headers["Cache-Control"] = "no-store"
    with connection(write=True) as db:
        if db.execute("SELECT 1 FROM factory_devices WHERE id=?", (device_id,)).fetchone() is None:
            raise HTTPException(404, "Device not found.")
        db.execute("""
            INSERT INTO dashboard_device_health(device_id, token_hash) VALUES (?, ?)
            ON CONFLICT(device_id) DO UPDATE SET token_hash=excluded.token_hash,
                last_seen=NULL, battery=NULL, firmware=NULL
        """, (device_id, digest(token)))
    return {"heartbeat_token": token}


class Heartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    battery: int | None = Field(default=None, ge=0, le=100)
    firmware: str | None = Field(default=None, max_length=80)


@router.post("/monitoring/devices/{device_id}/heartbeat", status_code=204)
def heartbeat(
    device_id: RecordId,
    body: Heartbeat,
    device_token: Annotated[str | None, Header(max_length=100)] = None,
):
    if not device_token:
        raise HTTPException(401, "Invalid device token.")
    with connection(write=True) as db:
        row = db.execute("""
            SELECT token_hash, last_seen FROM dashboard_device_health WHERE device_id=?
        """, (device_id,)).fetchone()
        if row is None or not secrets.compare_digest(row["token_hash"], digest(device_token)):
            raise HTTPException(401, "Invalid device token.")
        now = int(time.time())
        if row["last_seen"] is not None and now - row["last_seen"] < 5:
            raise HTTPException(429, "Wait before sending another heartbeat.")
        db.execute("""
            UPDATE dashboard_device_health SET last_seen=?, battery=?, firmware=? WHERE device_id=?
        """, (now, body.battery, body.firmware, device_id))
    return Response(status_code=204)


if __name__ == "__main__":
    migrate()
