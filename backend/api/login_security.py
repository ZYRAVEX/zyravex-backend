import hashlib
import ipaddress
import secrets
import time
from contextlib import closing
import sqlite3

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response

from backend.api.auth import current_user
from backend.database.init_db import DB_PATH

router = APIRouter(tags=["Login security"])
COOKIE = "zyravex_login_device"
COOLDOWN = 360
DEVICE_WINDOW = 3600


def database():
    db = sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True, timeout=10)
    db.execute("PRAGMA foreign_keys=ON")
    return db


def migrate():
    with closing(database()) as db:
        db.execute("PRAGMA journal_mode=WAL")
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS login_device_state(
                    key TEXT PRIMARY KEY, failures INTEGER NOT NULL,
                    blocked_until INTEGER NOT NULL, updated_at INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS login_account_state(
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    failures INTEGER NOT NULL DEFAULT 0,
                    locked_at INTEGER
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS login_device_expiry ON login_device_state(updated_at)")


def client_keys(request, response):
    supplied = request.cookies.get(COOKIE, "")
    device = supplied if len(supplied) == 43 and all(c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in supplied) else secrets.token_urlsafe(32)
    response.set_cookie(COOKIE, device, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=31536000)
    address = request.client.host if request.client else "unknown"
    try:
        address = str(ipaddress.ip_address(address))
    except ValueError:
        address = "unknown"
    return (key("ip:" + address), key("device:" + device))


def key(value):
    return hashlib.sha256(value.encode()).hexdigest()


def throttle(seconds):
    raise HTTPException(429, "Too many sign-in attempts. Try again later.",
                        headers={"Retry-After": str(max(1, seconds))})


def reserve(keys):
    """Reserve an attempt before phone resolution or password hashing."""
    now = int(time.time())
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM login_device_state WHERE updated_at < ?", (now - DEVICE_WINDOW,))
        states = []
        for identity in keys:
            row = db.execute(
                "SELECT failures, blocked_until FROM login_device_state WHERE key=?", (identity,)
            ).fetchone()
            if row and row[1] > now:
                throttle(row[1] - now)
            states.append((identity, row[0] if row and row[0] < 9 else 0))
        for identity, failures in states:
            next_count = failures + 1
            until = now + COOLDOWN if next_count == 6 or next_count >= 9 else 0
            db.execute("""
                INSERT INTO login_device_state VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET failures=excluded.failures,
                    blocked_until=excluded.blocked_until, updated_at=excluded.updated_at
            """, (identity, next_count, until, now))


def account_for(identifier):
    with closing(database()) as db:
        row = db.execute("""
            SELECT id FROM users WHERE email=? COLLATE NOCASE OR mobile=?
        """, (identifier, identifier)).fetchone()
    return row[0] if row else None


def check_account(user_id):
    if user_id is None:
        return
    with closing(database()) as db:
        row = db.execute("SELECT locked_at FROM login_account_state WHERE user_id=?", (user_id,)).fetchone()
    if row and row[0] is not None:
        raise HTTPException(401, "Invalid credentials.")


def settle(keys, user_id, success):
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not success:
            if user_id is not None:
                now = int(time.time())
                db.execute("""
                    INSERT INTO login_account_state(user_id, failures) VALUES (?, 1)
                    ON CONFLICT(user_id) DO UPDATE SET
                        failures=failures+1,
                        locked_at=CASE WHEN failures+1>=9 THEN COALESCE(locked_at, ?) ELSE locked_at END
                """, (user_id, now))
            return
        if user_id is not None:
            state = db.execute("SELECT locked_at FROM login_account_state WHERE user_id=?", (user_id,)).fetchone()
            if state and state[0] is not None:
                raise HTTPException(401, "Invalid credentials.")
            db.execute("DELETE FROM login_account_state WHERE user_id=?", (user_id,))
        db.execute("""
            UPDATE login_device_state
            SET failures=MAX(0, failures-1),
                blocked_until=CASE WHEN failures IN (6, 9) THEN 0 ELSE blocked_until END
            WHERE key=?
        """, (keys[0],))
        db.execute("DELETE FROM login_device_state WHERE key=?", (keys[1],))


@router.post("/admin/manage/users/{user_id}/unlock-login", status_code=204)
def unlock(user_id: Annotated[int, Path(ge=1, le=2**63-1)], actor: dict = Depends(current_user)):
    from backend.api.device_workflow import permissions_for
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.row_factory = sqlite3.Row
        if actor["role"] != "superadmin" and "security.unlock" not in permissions_for(db, actor["id"]):
            raise HTTPException(403, "Security administrator permission required.")
        if db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone() is None:
            raise HTTPException(404, "User not found.")
        db.execute("DELETE FROM login_account_state WHERE user_id=?", (user_id,))
        return Response(status_code=204)


if __name__ == "__main__":
    migrate()
