import os
import sqlite3
from contextlib import closing
from pathlib import Path

# ZYRAVEX_DB_PATH lets tests and staging point at another database file.
DB_PATH = (
    Path(os.environ["ZYRAVEX_DB_PATH"]).resolve()
    if os.environ.get("ZYRAVEX_DB_PATH")
    else Path(__file__).resolve().parent / "data" / "zyravex.sqlite3"
)


def initialize_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(DB_PATH)) as db:
        db.execute("PRAGMA foreign_keys = ON")

        with db:
            db.execute("BEGIN IMMEDIATE")

            db.execute("""
                CREATE TABLE IF NOT EXISTS organizations (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS password_setup_tokens (
                    user_id INTEGER PRIMARY KEY
                        REFERENCES users(id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at INTEGER NOT NULL
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    mobile TEXT,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (
                        role IN ('superadmin', 'operator')
                    ),
                    organization_id INTEGER REFERENCES organizations(id),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CHECK (
                        (role = 'superadmin' AND organization_id IS NULL)
                        OR
                        (role = 'operator' AND organization_id IS NOT NULL)
                    )
                )
            """)

            user_columns = {
                row[1] for row in db.execute("PRAGMA table_info(users)")
            }
            if "mobile" not in user_columns:
                db.execute("ALTER TABLE users ADD COLUMN mobile TEXT")

            db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS users_mobile_unique
                ON users (mobile)
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    id INTEGER PRIMARY KEY,
                    organization_id INTEGER NOT NULL REFERENCES organizations(id),
                    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
                    device_type TEXT NOT NULL CHECK (
                        device_type IN ('camera', 'webcam', 'mobile')
                    ),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (organization_id, name)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS models (
                    id INTEGER PRIMARY KEY,
                    organization_id INTEGER NOT NULL REFERENCES organizations(id),
                    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
                    version TEXT NOT NULL CHECK (length(trim(version)) > 0),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (organization_id, name, version)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY NOT NULL,
                    user_id INTEGER NOT NULL
                        REFERENCES users(id) ON DELETE CASCADE,
                    expires_at INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    user_id INTEGER PRIMARY KEY
                        REFERENCES users(id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    user_id INTEGER PRIMARY KEY
                        REFERENCES users(id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS support_tickets (
                    id INTEGER PRIMARY KEY,
                    requester_id INTEGER NOT NULL REFERENCES users(id),
                    subject TEXT NOT NULL CHECK (
                        length(trim(subject)) BETWEEN 1 AND 150
                    ),
                    category TEXT NOT NULL CHECK (
                        category IN ('complaint', 'technical_help', 'general_query')
                    ),
                    status TEXT NOT NULL DEFAULT 'open' CHECK (
                        status IN ('open', 'waiting_for_user', 'resolved')
                    ),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS support_messages (
                    id INTEGER PRIMARY KEY,
                    ticket_id INTEGER NOT NULL
                        REFERENCES support_tickets(id) ON DELETE CASCADE,
                    sender_id INTEGER NOT NULL REFERENCES users(id),
                    message TEXT NOT NULL CHECK (
                        length(trim(message)) BETWEEN 1 AND 4000
                    ),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS support_tickets_requester_idx
                ON support_tickets (requester_id, id)
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS support_messages_ticket_idx
                ON support_messages (ticket_id, id)
            """)
            db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS support_one_unresolved_ticket_idx
                ON support_tickets (requester_id)
                WHERE status IN ('open', 'waiting_for_user')
            """)

        tables = db.execute("""
            SELECT name
            FROM sqlite_schema
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()

    print(f"Database: {DB_PATH}")
    print("Tables:", ", ".join(name for (name,) in tables))


if __name__ == "__main__":
    initialize_database()