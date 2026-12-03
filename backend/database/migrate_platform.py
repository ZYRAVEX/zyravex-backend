"""Additive, idempotent migration for the platform features.

Creates and seeds:
  app_settings        key/value settings (maintenance mode lives here)
  subscription_plans  admin-editable subscription plans shown on the Subscription page
  task_definitions    the catalogue of tasks an admin can grant to roles
  work_items          concrete work an admin assigns to a role or a person

It also adds `description` and `dashboard_mode` to workflow_roles.

Safe to run any number of times. It runs automatically when the API starts, and
can be run by hand:  python -m backend.database.migrate_platform
"""

import json
import sqlite3
import time
from contextlib import closing

from backend.database.init_db import DB_PATH

DEFAULT_MAINTENANCE_MESSAGE = (
    "We're making Zyravex better. We'll be back shortly."
)

# Everything an administrator can hand over to a role. (key, label, description, view, sort_order)
# `view` is the dashboard tab the task opens. Each of these is enforced by the backend,
# so a role holding the task can really do it, and nobody else can.
BUILTIN_TASKS = [
    ("support.handle", "Review complaint tickets", "Read, answer and resolve customer support tickets.", "support", 10),
    ("device.register", "Add devices", "Register new devices in the factory register.", "fleet", 20),
    ("device.test", "Test devices", "Record pass or fail results for registered devices.", "fleet", 30),
    ("catalog.edit", "Edit the catalogue", "Change product names, descriptions, prices and photos.", "fleet", 40),
    ("catalog.publish", "Publish products", "Publish tested devices to the public catalogue.", "fleet", 50),
    ("plans.edit", "Edit subscription plans", "Change plan names, prices, highlights and the comparison table.", "plans", 60),
    ("subscriptions.manage", "Manage customer subscriptions", "Assign, edit or revoke the subscriptions customers have.", "subs", 70),
    ("users.view", "Look up customers", "Search customer accounts and see their details (read-only).", "users", 80),
    ("security.unlock", "Unlock accounts", "Clear sign-in locks on customer accounts.", "users", 90),
]

# Earlier versions seeded different wording. Upgrade it, but only where an admin hasn't changed it.
# (key, old label, old description, new label, new description)
RENAMES = [
    ("support.handle", "Handle support tickets", "Answer and resolve customer support tickets.",
     "Review complaint tickets", "Read, answer and resolve customer support tickets."),
    ("device.register", "Register devices", "Add new devices to the factory register.",
     "Add devices", "Register new devices in the factory register."),
]

# Starting plans. After the first run the database is the source of truth.
DEFAULT_PLANS = [
    {
        "slug": "free", "name": "Free", "tagline": "Try Zyravex with a single camera.",
        "monthly_minor": 0, "annual_minor": 0, "cta_label": "Start free", "is_popular": 0,
        "highlights": ["1 camera", "Live view in browser and app", "Record short clips", "Basic device health"],
        "features": [("Cameras", "1"), ("Live view in browser and app", True), ("Saved clips", "Up to 5"),
                     ("AI person and vehicle alerts", False), ("Package and loitering detection", False),
                     ("Device health", "Basic"), ("Team access and roles", False), ("Support", "Tickets")],
    },
    {
        "slug": "plus", "name": "Plus", "tagline": "For homes and small shops.",
        "monthly_minor": 29900, "annual_minor": 287000, "cta_label": "Choose Plus", "is_popular": 1,
        "highlights": ["Up to 4 cameras", "AI person and vehicle alerts", "50 saved clips", "Full device health reports"],
        "features": [("Cameras", "Up to 4"), ("Live view in browser and app", True), ("Saved clips", "Up to 50"),
                     ("AI person and vehicle alerts", True), ("Package and loitering detection", False),
                     ("Device health", "Full"), ("Team access and roles", False), ("Support", "Tickets")],
    },
    {
        "slug": "pro", "name": "Pro", "tagline": "For busy sites with more to watch.",
        "monthly_minor": 79900, "annual_minor": 767000, "cta_label": "Choose Pro", "is_popular": 0,
        "highlights": ["Up to 16 cameras", "Package and loitering detection", "500 saved clips", "Priority support tickets"],
        "features": [("Cameras", "Up to 16"), ("Live view in browser and app", True), ("Saved clips", "Up to 500"),
                     ("AI person and vehicle alerts", True), ("Package and loitering detection", True),
                     ("Device health", "Full"), ("Team access and roles", False), ("Support", "Priority tickets")],
    },
    {
        "slug": "business", "name": "Business", "tagline": "For teams, offices and warehouses.",
        "monthly_minor": None, "annual_minor": None, "cta_label": "Talk to us", "is_popular": 0,
        "highlights": ["Unlimited cameras", "Team access and roles", "Fleet-wide health view", "A dedicated contact"],
        "features": [("Cameras", "Unlimited"), ("Live view in browser and app", True), ("Saved clips", "Unlimited"),
                     ("AI person and vehicle alerts", True), ("Package and loitering detection", True),
                     ("Device health", "Full + fleet view"), ("Team access and roles", True),
                     ("Support", "Dedicated contact")],
    },
]


def _columns(db, table):
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def migrate() -> None:
    # The workflow tables are created by the device workflow migration.
    from backend.api.device_workflow import migrate_device_workflow

    migrate_device_workflow()
    now = int(time.time())

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            db.execute("BEGIN IMMEDIATE")

            db.execute("""
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY NOT NULL,
                    value TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                )
            """)
            db.execute(
                "INSERT OR IGNORE INTO app_settings(key, value, updated_at) VALUES ('maintenance_enabled', '0', ?)",
                (now,),
            )
            db.execute(
                "INSERT OR IGNORE INTO app_settings(key, value, updated_at) VALUES ('maintenance_message', ?, ?)",
                (DEFAULT_MAINTENANCE_MESSAGE, now),
            )

            db.execute("""
                CREATE TABLE IF NOT EXISTS subscription_plans (
                    id INTEGER PRIMARY KEY,
                    slug TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 60),
                    tagline TEXT NOT NULL DEFAULT '',
                    monthly_minor INTEGER CHECK (monthly_minor IS NULL OR monthly_minor >= 0),
                    annual_minor INTEGER CHECK (annual_minor IS NULL OR annual_minor >= 0),
                    cta_label TEXT NOT NULL DEFAULT 'Choose plan',
                    is_popular INTEGER NOT NULL DEFAULT 0 CHECK (is_popular IN (0, 1)),
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    highlights TEXT NOT NULL DEFAULT '[]',
                    features TEXT NOT NULL DEFAULT '[]',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
            """)
            seeded = db.execute("SELECT 1 FROM app_settings WHERE key = 'plans_seeded'").fetchone()
            if not seeded:
                if db.execute("SELECT COUNT(*) FROM subscription_plans").fetchone()[0] == 0:
                    for order, plan in enumerate(DEFAULT_PLANS, start=1):
                        db.execute(
                            """
                            INSERT INTO subscription_plans(slug, name, tagline, monthly_minor, annual_minor,
                                cta_label, is_popular, sort_order, highlights, features, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (plan["slug"], plan["name"], plan["tagline"], plan["monthly_minor"],
                             plan["annual_minor"], plan["cta_label"], plan["is_popular"], order * 10,
                             json.dumps(plan["highlights"]),
                             json.dumps([{"label": a, "value": b} for a, b in plan["features"]]),
                             now, now),
                        )
                db.execute("INSERT INTO app_settings(key, value, updated_at) VALUES ('plans_seeded', '1', ?)", (now,))

            db.execute("""
                CREATE TABLE IF NOT EXISTS task_definitions (
                    key TEXT PRIMARY KEY NOT NULL,
                    label TEXT NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 80),
                    description TEXT NOT NULL DEFAULT '',
                    view TEXT NOT NULL DEFAULT 'work',
                    builtin INTEGER NOT NULL DEFAULT 0 CHECK (builtin IN (0, 1)),
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                    sort_order INTEGER NOT NULL DEFAULT 100
                )
            """)
            for key, label, description, view, order in BUILTIN_TASKS:
                db.execute(
                    """
                    INSERT OR IGNORE INTO task_definitions(key, label, description, view, builtin, sort_order)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (key, label, description, view, order),
                )
            for key, old_label, old_description, label, description in RENAMES:
                db.execute(
                    "UPDATE task_definitions SET label = ?, description = ? WHERE key = ? AND label = ? AND description = ?",
                    (label, description, key, old_label, old_description),
                )
            # Unlocking accounts now has a screen (the customer lookup).
            db.execute("UPDATE task_definitions SET view = 'users' WHERE key = 'security.unlock' AND view = 'work'")

            role_columns = _columns(db, "workflow_roles")
            if "description" not in role_columns:
                db.execute("ALTER TABLE workflow_roles ADD COLUMN description TEXT NOT NULL DEFAULT ''")
            if "dashboard_mode" not in role_columns:
                db.execute("ALTER TABLE workflow_roles ADD COLUMN dashboard_mode TEXT NOT NULL DEFAULT 'extend'")
                # A Manufacturer works from a work dashboard, not the customer one.
                db.execute(
                    "UPDATE workflow_roles SET dashboard_mode = 'replace' WHERE lower(name) = 'manufacturer'"
                )

            db.execute("""
                CREATE TABLE IF NOT EXISTS work_items (
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 150),
                    description TEXT NOT NULL DEFAULT '',
                    task_key TEXT REFERENCES task_definitions(key) ON DELETE SET NULL,
                    role_id INTEGER REFERENCES workflow_roles(id) ON DELETE CASCADE,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'in_progress', 'done')),
                    due_at INTEGER,
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    completed_by INTEGER REFERENCES users(id),
                    completed_at INTEGER,
                    CHECK (role_id IS NOT NULL OR user_id IS NOT NULL)
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS work_items_by_role ON work_items(role_id, status)")
            db.execute("CREATE INDEX IF NOT EXISTS work_items_by_user ON work_items(user_id, status)")


if __name__ == "__main__":
    migrate()
    print("Platform migration complete:", DB_PATH)
