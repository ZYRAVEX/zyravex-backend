import sqlite3
from contextlib import closing
from hashlib import sha256
from os import getenv
from secrets import token_urlsafe
from time import time

from backend.database.init_db import DB_PATH
from backend.services.create_superadmin import (
    hash_password,
    normalize_mobile,
    verify_password,
)

SESSION_LIFETIME = (
    None if getenv("ZYRAVEX_LOCAL_PERSISTENT_SESSIONS") == "1" else 3600
)
DUMMY_PASSWORD_HASH = hash_password(token_urlsafe(32))


def login(identifier: str, password: str) -> str | None:
    identifier = identifier.strip()
    email = None
    mobile = None

    if "@" in identifier:
        email = identifier.lower()
    else:
        try:
            mobile = normalize_mobile(identifier)
        except ValueError:
            return None

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")

        user = db.execute(
            """
            SELECT id, password_hash
            FROM users
            WHERE email = ? OR mobile = ?
            """,
            (email, mobile),
        ).fetchone()

        password_hash = user[1] if user is not None else DUMMY_PASSWORD_HASH
        if not verify_password(password, password_hash) or user is None:
            return None

        token = token_urlsafe(32)
        token_hash = sha256(token.encode("utf-8")).hexdigest()
        now = int(time())
        expires_at = None if SESSION_LIFETIME is None else now + SESSION_LIFETIME

        with db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            db.execute(
                """
                INSERT INTO sessions (token_hash, user_id, expires_at)
                VALUES (?, ?, ?)
                """,
                (token_hash, user[0], expires_at),
            )

    return token


def get_session_user(token: str) -> dict | None:
    token_hash = sha256(token.encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        user = db.execute(
            """
            SELECT u.id, u.email, u.mobile, u.role, u.organization_id
            FROM sessions AS s
            JOIN users AS u ON u.id = s.user_id
            WHERE s.token_hash = ?
              AND (s.expires_at IS NULL OR s.expires_at > ?)
            """,
            (token_hash, int(time())),
        ).fetchone()

    return dict(user) if user is not None else None


def revoke_session(token: str) -> None:
    token_hash = sha256(token.encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        with db:
            db.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (token_hash,),
            )