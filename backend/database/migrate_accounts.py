from contextlib import closing
import sqlite3

from backend.database.init_db import DB_PATH


def migrate_accounts() -> None:
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        # Rebuild the tables while preserving references to their existing IDs.
        db.execute("PRAGMA foreign_keys = OFF")

        with db:
            db.execute("BEGIN IMMEDIATE")

            columns = {
                row[1] for row in db.execute("PRAGMA table_info(users)")
            }
            if "account_scope" in columns:
                print("Account migration already applied.")
                return

            db.execute("""
                CREATE TABLE roles (
                    name TEXT PRIMARY KEY NOT NULL,
                    scope TEXT NOT NULL CHECK (
                        scope IN ('platform', 'organization', 'personal')
                    ),
                    UNIQUE (name, scope)
                )
            """)

            db.executemany(
                "INSERT INTO roles (name, scope) VALUES (?, ?)",
                [
                    ("superadmin", "platform"),
                    ("admin", "organization"),
                    ("consumer", "personal"),
                ],
            )

            db.execute("""
                INSERT INTO roles (name, scope)
                SELECT 'operator', 'organization'
                WHERE EXISTS (SELECT 1 FROM users WHERE role = 'operator')
            """)

            db.execute("""
                CREATE TABLE users_new (
                    id INTEGER PRIMARY KEY,
                    first_name TEXT,
                    last_name TEXT,
                    username TEXT COLLATE NOCASE UNIQUE,
                    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    mobile TEXT,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    account_scope TEXT NOT NULL,
                    organization_id INTEGER REFERENCES organizations(id),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                    UNIQUE (id, account_scope),
                    FOREIGN KEY (role, account_scope) REFERENCES roles(name, scope),

                    CHECK (
                        (account_scope = 'organization' AND organization_id IS NOT NULL)
                        OR
                        (account_scope IN ('platform', 'personal') AND organization_id IS NULL)
                    )
                )
            """)

            db.execute("""
                INSERT INTO users_new (
                    id, email, mobile, password_hash, role,
                    account_scope, organization_id, created_at
                )
                SELECT
                    u.id, u.email, u.mobile, u.password_hash, u.role,
                    r.scope, u.organization_id, u.created_at
                FROM users AS u
                LEFT JOIN roles AS r ON r.name = u.role
            """)

            db.execute("""
                CREATE TABLE devices_new (
                    id INTEGER PRIMARY KEY,
                    organization_id INTEGER REFERENCES organizations(id),
                    owner_user_id INTEGER,
                    owner_scope TEXT GENERATED ALWAYS AS ('personal') VIRTUAL,
                    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
                    device_type TEXT NOT NULL CHECK (
                        device_type IN ('camera', 'webcam', 'mobile')
                    ),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                    FOREIGN KEY (owner_user_id, owner_scope)
                        REFERENCES users(id, account_scope),

                    CHECK (
                        (organization_id IS NOT NULL AND owner_user_id IS NULL)
                        OR
                        (organization_id IS NULL AND owner_user_id IS NOT NULL)
                    ),

                    UNIQUE (organization_id, name),
                    UNIQUE (owner_user_id, name)
                )
            """)

            db.execute("""
                INSERT INTO devices_new (
                    id, organization_id, name, device_type, created_at
                )
                SELECT id, organization_id, name, device_type, created_at
                FROM devices
            """)

            db.execute("DROP TABLE devices")
            db.execute("ALTER TABLE devices_new RENAME TO devices")

            db.execute("DROP TABLE users")
            db.execute("ALTER TABLE users_new RENAME TO users")

            db.execute("""
                CREATE UNIQUE INDEX users_mobile_unique ON users (mobile)
            """)

            db.execute("""
                CREATE TABLE identity_verifications (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    proof_type TEXT NOT NULL CHECK (proof_type IN ('pan', 'aadhaar')),
                    status TEXT NOT NULL DEFAULT 'pending' CHECK (
                        status IN ('pending', 'verified', 'rejected')
                    ),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            violations = db.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise RuntimeError(f"Foreign key violations: {violations}")

        db.execute("PRAGMA foreign_keys = ON")

    print("Account migration complete.")


if __name__ == "__main__":
    migrate_accounts()