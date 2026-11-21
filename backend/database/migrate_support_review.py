import sqlite3
from contextlib import closing

from backend.database.init_db import DB_PATH


def migrate_support_review() -> None:
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")

        with db:
            db.execute("BEGIN IMMEDIATE")

            columns = {
                row[1] for row in db.execute("PRAGMA table_info(support_tickets)")
            }

            if "review_status" not in columns:
                db.execute("""
                    ALTER TABLE support_tickets
                    ADD COLUMN review_status TEXT NOT NULL DEFAULT 'approved'
                    CHECK (review_status IN ('pending', 'approved', 'rejected'))
                """)
                db.execute("""
                    ALTER TABLE support_tickets
                    ADD COLUMN reviewed_by INTEGER REFERENCES users(id)
                """)
                db.execute("""
                    ALTER TABLE support_tickets ADD COLUMN reviewed_at TEXT
                """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS support_ticket_images (
                    ticket_id INTEGER PRIMARY KEY
                        REFERENCES support_tickets(id) ON DELETE CASCADE,
                    media_type TEXT NOT NULL
                        CHECK (media_type IN ('image/jpeg', 'image/png')),
                    content BLOB NOT NULL
                        CHECK (length(content) BETWEEN 1 AND 5242880)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS role_permissions (
                    role_name TEXT NOT NULL REFERENCES roles(name) ON DELETE CASCADE,
                    permission TEXT NOT NULL,
                    PRIMARY KEY (role_name, permission)
                )
            """)

            db.execute("""
                INSERT INTO role_permissions (role_name, permission)
                VALUES ('superadmin', 'support.handle')
                ON CONFLICT (role_name, permission) DO NOTHING
            """)

    print("Support review migration complete.")


if __name__ == "__main__":
    migrate_support_review()