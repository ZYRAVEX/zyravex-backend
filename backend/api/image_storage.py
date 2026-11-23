"""Private image files for Zyravex. Run as a module after database setup."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from backend.database.init_db import DB_PATH

IMAGE_ROOT = Path(__file__).resolve().parents[1] / "uploads" / "images"
DEVICE_FOLDERS = {
    "pcb": "device_registration/pcb",
    "enclosure": "device_registration/enclosure",
    "assembled": "device_registration/assembled",
}
SUPPORT_FOLDER = "support_tickets"
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png"}


def device_image_path(kind, filename):
    return IMAGE_ROOT / DEVICE_FOLDERS[kind] / filename


@contextmanager
def image_writes():
    """Remove files written by a request if its database transaction fails."""
    written = []

    def save(folder, media_type, content):
        directory = IMAGE_ROOT / folder
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (uuid4().hex + EXTENSIONS[media_type])
        with path.open("xb") as file:
            written.append(path)
            file.write(content)
        return path.name

    try:
        yield save
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise


def migrate_images():
    with image_writes() as save, closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}

        if "support_tickets" in tables:
            db.execute("""
                CREATE TABLE IF NOT EXISTS support_ticket_image_files (
                    ticket_id INTEGER PRIMARY KEY REFERENCES support_tickets(id) ON DELETE CASCADE,
                    media_type TEXT NOT NULL,
                    filename TEXT NOT NULL
                )
            """)
            if "support_ticket_images" in tables:
                for ticket_id, media_type, content in db.execute("""
                    SELECT old.ticket_id, old.media_type, old.content
                    FROM support_ticket_images AS old
                    LEFT JOIN support_ticket_image_files AS files USING (ticket_id)
                    WHERE files.ticket_id IS NULL
                """):
                    filename = save(SUPPORT_FOLDER, media_type, content)
                    db.execute(
                        "INSERT INTO support_ticket_image_files VALUES (?, ?, ?)",
                        (ticket_id, media_type, filename),
                    )

        if "factory_devices" in tables:
            db.execute("""
                CREATE TABLE IF NOT EXISTS factory_device_image_files (
                    device_id INTEGER NOT NULL REFERENCES factory_devices(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL CHECK(kind IN ('pcb', 'enclosure', 'assembled')),
                    media_type TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    PRIMARY KEY (device_id, kind)
                )
            """)
            if "factory_device_images" in tables:
                for device_id, kind, media_type, content in db.execute("""
                    SELECT old.device_id, old.kind, old.media_type, old.content
                    FROM factory_device_images AS old
                    LEFT JOIN factory_device_image_files AS files USING (device_id, kind)
                    WHERE files.device_id IS NULL
                """):
                    filename = save(DEVICE_FOLDERS[kind], media_type, content)
                    db.execute(
                        "INSERT INTO factory_device_image_files VALUES (?, ?, ?, ?)",
                        (device_id, kind, media_type, filename),
                    )


if __name__ == "__main__":
    migrate_images()
