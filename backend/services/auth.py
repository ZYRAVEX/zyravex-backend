from contextlib import closing
from hashlib import sha256
from secrets import token_urlsafe
import sqlite3
from time import time

from backend.database.init_db import DB_PATH
from backend.services.create_superadmin import (
    hash_password,
    normalize_mobile,
    verify_password,
)

SESSION_LIFETIME = 3600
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

        password_hash = user[1] if user else DUMMY_PASSWORD_HASH
        if not verify_password(password, password_hash) or user is None:
            return None

        token = token_urlsafe(32)
        token_hash = sha256(token.encode("ascii")).hexdigest()
        now = int(time())

        with db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            db.execute(
                """
                INSERT INTO sessions (token_hash, user_id, expires_at)
                VALUES (?, ?, ?)
                """,
                (token_hash, user[0], now + SESSION_LIFETIME),
            )

    return token