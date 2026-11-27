"""Mount the Zyravex PWA and publish owner-scoped operational diagnostics."""

import hashlib
import re
import secrets
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from backend.api.device_workflow import AdminOnly, RecordId, SignedIn, connection
from backend.database.init_db import DB_PATH
from backend.services.create_superadmin import hash_password, normalize_mobile, verify_password

router = APIRouter(tags=["Zyravex web app"])
START = time.monotonic()
WEB_ROOT = Path(__file__).resolve().parents[1] / "webapp"
HEARTBEAT_TIMEOUT = 120


def install(app):
    from backend.api import social_auth

    app.include_router(social_auth.router)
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


class ConsumerSignup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_]+$")
    email: str = Field(min_length=3, max_length=254)
    mobile: str = Field(min_length=1, max_length=32)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    password: SecretStr


def account_mobile(value, country):
    try:
        if country is None:
            return normalize_mobile(value)
        import phonenumbers

        if country not in phonenumbers.SUPPORTED_REGIONS or not re.fullmatch(r"[0-9 ()-]+", value):
            raise ValueError("Select a country and enter the local mobile number.")
        try:
            number = phonenumbers.parse(value, country)
        except phonenumbers.NumberParseException as exc:
            raise ValueError("Enter a valid local mobile number.") from exc
        if number.country_code != phonenumbers.country_code_for_region(country) or not phonenumbers.is_possible_number(number):
            raise ValueError("Enter a valid mobile number for the selected country.")
        return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/webapp/signup", status_code=201)
def signup(body: ConsumerSignup, response: Response):
    response.headers["Cache-Control"] = "no-store"
    email = body.email.lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid email address.")
    mobile = account_mobile(body.mobile, body.country)
    password = body.password.get_secret_value()
    if not password.strip():
        raise HTTPException(422, "Enter a password that is not blank.")
    password_hash = hash_password(password)
    try:
        with connection(write=True) as db:
            cols = {column["name"] for column in db.execute("PRAGMA table_info(users)")}
            if not {"first_name", "last_name", "username", "account_scope"}.issubset(cols):
                raise HTTPException(503, "Run the existing consumer account migration first.")
            db.execute("""
                INSERT INTO users(first_name, last_name, username, email, mobile,
                                  password_hash, role, account_scope, organization_id)
                VALUES (?, ?, ?, ?, ?, ?, 'consumer', 'personal', NULL)
            """, (body.first_name, body.last_name, body.username.lower(), email, mobile, password_hash))
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode in (sqlite3.SQLITE_CONSTRAINT_UNIQUE, sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY):
            raise HTTPException(409, "Username, email, or mobile is already in use.") from exc
        raise
    return {"role": "consumer"}


@router.get("/webapp/country-codes")
def country_codes():
    import phonenumbers

    return [
        {"region": region, "code": phonenumbers.country_code_for_region(region)}
        for region in sorted(phonenumbers.SUPPORTED_REGIONS)
    ]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_]+$")
    email: str = Field(min_length=3, max_length=254)
    mobile: str = Field(min_length=1, max_length=32)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    current_password: SecretStr


@router.put("/webapp/profile")
def update_profile(body: ProfileUpdate, actor: SignedIn, response: Response):
    if actor["role"] != "consumer":
        raise HTTPException(403, "A consumer account is required.")
    response.headers["Cache-Control"] = "no-store"
    email = body.email.lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid email address.")
    mobile = account_mobile(body.mobile, body.country)

    with connection() as db:
        row = db.execute("SELECT password_hash FROM users WHERE id=? AND role='consumer'",
                         (actor["id"],)).fetchone()
    if row is None or not verify_password(body.current_password.get_secret_value(), row["password_hash"]):
        raise HTTPException(403, "Current password is incorrect.")

    try:
        with connection(write=True) as db:
            previous = db.execute(
                "SELECT email, mobile FROM users WHERE id=? AND role='consumer' AND password_hash=?",
                (actor["id"], row["password_hash"]),
            ).fetchone()
            if previous is None:
                raise HTTPException(409, "Account changed. Refresh the page and try again.")
            db.execute("""
                UPDATE users SET first_name=?, last_name=?, username=?, email=?, mobile=? WHERE id=?
            """, (body.first_name, body.last_name, body.username.lower(), email, mobile, actor["id"]))
            if (previous["email"], previous["mobile"]) != (email, mobile):
                for table in ("password_reset_tokens", "password_setup_tokens"):
                    if db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",
                                  (table,)).fetchone():
                        db.execute(f"DELETE FROM {table} WHERE user_id=?", (actor["id"],))
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode in (sqlite3.SQLITE_CONSTRAINT_UNIQUE, sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY):
            raise HTTPException(409, "Username, email, or mobile is already in use.") from exc
        raise
    return {"username": body.username.lower(), "email": email, "mobile": mobile}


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
    from backend.api import social_auth

    migrate()
    social_auth.migrate()
