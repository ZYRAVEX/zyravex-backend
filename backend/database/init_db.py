from contextlib import closing
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "data" / "zyravex.sqlite3"


def initialize_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(DB_PATH)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript("""
            BEGIN;

            CREATE TABLE IF NOT EXISTS organizations (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('superadmin', 'operator')),
                organization_id INTEGER REFERENCES organizations(id),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (
                    (role = 'superadmin' AND organization_id IS NULL)
                    OR
                    (role = 'operator' AND organization_id IS NOT NULL)
                )
            );

            COMMIT;
        """)

        tables = connection.execute("""
            SELECT name
            FROM sqlite_schema
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()

    print(f"Database: {DB_PATH}")
    print("Tables:", ", ".join(name for (name,) in tables))


if __name__ == "__main__":
    initialize_database()