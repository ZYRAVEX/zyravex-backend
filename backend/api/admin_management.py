"""Admin management router and additive SQLite migration."""

import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import Field, SecretStr

from backend.api.device_workflow import (
    AdminOnly,
    Input,
    RecordId,
    SignedIn,
    connection,
    device_record,
    migrate_device_workflow,
    permissions_for,
    read_device_photo,
    require_permission,
)
from backend.api.image_storage import (
    DEVICE_FOLDERS,
    IMAGE_ROOT,
    device_image_path,
    image_writes,
    migrate_images,
)
from backend.services.create_superadmin import hash_password, normalize_mobile


router = APIRouter(prefix="/admin/manage", tags=["Admin Management"])
USER_FIELDS = "id, username, email, mobile, role, organization_id, created_at"
CATALOG_FOLDER = "catalog_products"
EMAIL_PATTERN = r"^[^\s@]+@[^\s@]+\.[^\s@]+$"
logger = logging.getLogger(__name__)


class Profile(Input):
    username: str = Field(
        min_length=2, max_length=60, pattern=r"^[a-zA-Z0-9_.-]+$"
    )
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    mobile: str = Field(default="", max_length=40)
    password: SecretStr | None = Field(default=None, min_length=12, max_length=128)


class CreateUser(Profile):
    password: SecretStr = Field(min_length=12, max_length=128)
    organization_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    first_name: str = Field(default="", max_length=100)
    last_name: str = Field(default="", max_length=100)


class DeviceEdit(Input):
    serial_number: str = Field(min_length=1, max_length=100)
    model_code: str | None = Field(default=None, min_length=1, max_length=80)


def columns(db, table):
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}


def migrate():
    migrate_device_workflow()
    migrate_images()

    with connection(write=True) as db:
        if "username" not in columns(db, "users"):
            db.execute("ALTER TABLE users ADD COLUMN username TEXT COLLATE NOCASE")

        db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS admin_users_username
            ON users(username COLLATE NOCASE)
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS disabled_accounts (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS catalog_image_files (
                model_code TEXT NOT NULL
                    REFERENCES catalog_products(model_code) ON DELETE CASCADE,
                kind TEXT NOT NULL CHECK(kind IN ('pcb', 'enclosure', 'assembled')),
                media_type TEXT NOT NULL,
                filename TEXT NOT NULL,
                PRIMARY KEY(model_code, kind)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS catalog_gallery_images (
                id INTEGER PRIMARY KEY,
                model_code TEXT NOT NULL
                    REFERENCES catalog_products(model_code) ON DELETE CASCADE,
                media_type TEXT NOT NULL,
                filename TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS catalog_gallery_by_model
            ON catalog_gallery_images(model_code, id)
        """)

        if "price_minor" not in columns(db, "catalog_products"):
            db.execute("""
                ALTER TABLE catalog_products ADD COLUMN price_minor INTEGER
                CHECK(price_minor >= 0)
            """)


def user_record(db, user_id):
    row = db.execute(
        f"""
        SELECT {USER_FIELDS},
            EXISTS(
                SELECT 1 FROM disabled_accounts WHERE user_id = users.id
            ) AS disabled
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()

    if row is None:
        raise HTTPException(404, "User not found.")

    return dict(row)


def mobile_value(mobile):
    try:
        return normalize_mobile(mobile) if mobile else None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def revoke_sessions(db, user_id):
    for name in ("sessions", "password_reset_tokens", "password_setup_tokens"):
        exists = db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?",
            (name,),
        ).fetchone()

        if exists:
            db.execute(f"DELETE FROM {name} WHERE user_id = ?", (user_id,))


@router.get("/organizations", dependencies=AdminOnly)
def organizations():
    with connection() as db:
        return [
            dict(row)
            for row in db.execute("SELECT id, name FROM organizations ORDER BY name")
        ]


@router.get("/users", dependencies=AdminOnly)
def list_users():
    with connection() as db:
        return [
            dict(row)
            for row in db.execute(f"""
                SELECT {USER_FIELDS},
                    EXISTS(
                        SELECT 1 FROM disabled_accounts WHERE user_id = users.id
                    ) AS disabled
                FROM users
                ORDER BY id
            """)
        ]


@router.get("/users/{user_id}", dependencies=AdminOnly)
def get_user(user_id: RecordId):
    with connection() as db:
        return user_record(db, user_id)


@router.post("/users", status_code=201, dependencies=AdminOnly)
def add_user(body: CreateUser):
    mobile = mobile_value(body.mobile)
    password_hash = hash_password(body.password.get_secret_value())

    with connection(write=True) as db:
        organization_id = body.organization_id
        known = columns(db, "users")

        if organization_id is None:
            if "account_scope" not in known:
                raise HTTPException(
                    422, "This database needs the personal-account schema."
                )
            role = "consumer"
            scope = "personal"
        else:
            organization = db.execute(
                "SELECT 1 FROM organizations WHERE id = ?",
                (organization_id,),
            ).fetchone()
            if organization is None:
                raise HTTPException(422, "Choose an existing organization.")

            role = "admin" if "account_scope" in known else "operator"
            scope = "organization"

        fields = {
            "username": body.username.lower(),
            "email": body.email.lower(),
            "mobile": mobile,
            "password_hash": password_hash,
            "role": role,
            "organization_id": organization_id,
        }

        if "account_scope" in known:
            fields["account_scope"] = scope

        for name in ("first_name", "last_name"):
            if name in known:
                value = getattr(body, name)
                if not value:
                    raise HTTPException(422, "First name and last name are required.")
                fields[name] = value

        field_names = ", ".join(fields)
        placeholders = ", ".join("?" for _ in fields)

        try:
            added = db.execute(
                f"INSERT INTO users ({field_names}) VALUES ({placeholders})",
                tuple(fields.values()),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                409, "Account details conflict with an existing user or account schema."
            ) from exc

        return user_record(db, added.lastrowid)


@router.put("/users/{user_id}", dependencies=AdminOnly)
def update_user(user_id: RecordId, body: Profile, actor: SignedIn):
    new_hash = hash_password(body.password.get_secret_value()) if body.password else None

    with connection(write=True) as db:
        target = user_record(db, user_id)
        if target["role"] == "superadmin" and user_id != actor["id"]:
            raise HTTPException(403, "Another superadmin's details are protected.")
        if target["disabled"]:
            raise HTTPException(409, "This account has been deleted.")

        try:
            db.execute(
                """
                UPDATE users
                SET username = ?,
                    email = ?,
                    mobile = CASE WHEN ? THEN ? ELSE mobile END,
                    password_hash = COALESCE(?, password_hash)
                WHERE id = ?
                """,
                (
                    body.username.lower(),
                    body.email.lower(),
                    "mobile" in body.model_fields_set,
                    mobile_value(body.mobile),
                    new_hash,
                    user_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                409, "Username, email or phone number already in use."
            ) from exc

        if new_hash is not None:
            revoke_sessions(db, user_id)

        return user_record(db, user_id)


@router.delete("/users/{user_id}", status_code=204, dependencies=AdminOnly)
def delete_user(user_id: RecordId):
    with connection(write=True) as db:
        if user_record(db, user_id)["role"] == "superadmin":
            raise HTTPException(403, "Superadmin accounts cannot be deleted here.")

        from secrets import token_hex

        marker = token_hex(20)
        fields = {
            "email": f"deleted-{marker}@deleted.invalid",
            "username": "deleted_" + marker,
            "mobile": None,
            "password_hash": "!deleted",
        }
        for name in ("first_name", "last_name"):
            if name in columns(db, "users"):
                fields[name] = "Deleted"
        assignments = ", ".join(f"{name}=?" for name in fields)
        db.execute(f"UPDATE users SET {assignments} WHERE id=?", (*fields.values(), user_id))
        db.execute("INSERT OR IGNORE INTO disabled_accounts VALUES (?)", (user_id,))
        revoke_sessions(db, user_id)
        db.execute("DELETE FROM workflow_role_members WHERE user_id = ?", (user_id,))


@router.get("/devices")
def devices(actor: SignedIn):
    with connection() as db:
        if not permissions_for(db, actor["id"]).intersection(
            {"device.register", "device.test", "catalog.publish", "catalog.edit"}
        ):
            raise HTTPException(403, "Device workflow access required.")

        return [
            dict(row)
            for row in db.execute("""
                SELECT d.*, p.name, p.description, p.price_minor
                FROM factory_devices AS d
                LEFT JOIN catalog_products AS p ON p.approved_device_id = d.id
                ORDER BY d.id DESC
            """)
        ]


@router.put("/devices/{device_id}", dependencies=AdminOnly)
def update_device(device_id: RecordId, body: DeviceEdit):
    with connection(write=True) as db:
        device = device_record(db, device_id)
        model = body.model_code or device["model_code"]

        if model != device["model_code"] and device["status"] != "pending_test":
            raise HTTPException(409, "A tested device's model code cannot be changed.")

        try:
            db.execute(
                "UPDATE factory_devices SET serial_number = ?, model_code = ? WHERE id = ?",
                (body.serial_number, model, device_id),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "Serial number already in use.") from exc

        return dict(device_record(db, device_id))


def remove_files(paths):
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove obsolete image %s", path.name)


@router.delete("/devices/{device_id}", status_code=204, dependencies=AdminOnly)
def delete_device(device_id: RecordId):
    with connection(write=True) as db:
        device_record(db, device_id)

        claims_table = db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='consumer_camera_claims'"
        ).fetchone()
        if claims_table and db.execute(
            "SELECT 1 FROM consumer_camera_claims WHERE device_id=? AND owner_id IS NOT NULL",
            (device_id,),
        ).fetchone():
            raise HTTPException(409, "A consumer-owned device cannot be deleted.")

        paths = [
            device_image_path(row["kind"], row["filename"])
            for row in db.execute(
                "SELECT kind, filename FROM factory_device_image_files WHERE device_id = ?",
                (device_id,),
            )
        ]

        paths.extend(
            IMAGE_ROOT / CATALOG_FOLDER / row["filename"]
            for row in db.execute(
                """
                SELECT files.filename
                FROM catalog_image_files AS files
                JOIN catalog_products AS product USING (model_code)
                WHERE product.approved_device_id = ?
                """,
                (device_id,),
            )
        )

        paths.extend(
            IMAGE_ROOT / CATALOG_FOLDER / row["filename"]
            for row in db.execute(
                """
                SELECT gallery.filename
                FROM catalog_gallery_images AS gallery
                JOIN catalog_products AS product USING (model_code)
                WHERE product.approved_device_id = ?
                """,
                (device_id,),
            )
        )

        db.execute("DELETE FROM catalog_products WHERE approved_device_id = ?", (device_id,))
        db.execute("DELETE FROM factory_device_tests WHERE device_id = ?", (device_id,))
        db.execute("DELETE FROM factory_devices WHERE id = ?", (device_id,))

    remove_files(paths)


@router.put("/devices/{device_id}/catalog")
def edit_catalog(
    device_id: RecordId,
    actor: SignedIn,
    name: Annotated[str, Form(min_length=1, max_length=120)],
    description: Annotated[str, Form(max_length=2000)] = "",
    price_minor: Annotated[int | None, Form(ge=0, le=2**63 - 1)] = None,
    product_images: Annotated[list[UploadFile] | None, File()] = None,
    pcb_image: Annotated[UploadFile | None, File()] = None,
    enclosure_image: Annotated[UploadFile | None, File()] = None,
    assembled_image: Annotated[UploadFile | None, File()] = None,
):
    with connection() as db:
        require_permission(db, actor, "catalog.edit")

    if not name.strip():
        raise HTTPException(422, "Enter a product name.")

    photos = [
        (kind, *read_device_photo(upload))
        for kind, upload in zip(DEVICE_FOLDERS, (pcb_image, enclosure_image, assembled_image))
        if upload is not None
    ]
    replaced = []

    with image_writes() as save, connection(write=True) as db:
        require_permission(db, actor, "catalog.edit")

        listing = db.execute(
            """
            UPDATE catalog_products
            SET name = ?, description = ?, price_minor = COALESCE(?, price_minor)
            WHERE approved_device_id = ?
            RETURNING model_code, name, description, price_minor
            """,
            (name.strip(), description.strip(), price_minor, device_id),
        ).fetchone()

        if listing is None:
            raise HTTPException(404, "Published listing not found.")

        for kind, media_type, content in photos:
            previous = db.execute(
                "SELECT filename FROM catalog_image_files WHERE model_code = ? AND kind = ?",
                (listing["model_code"], kind),
            ).fetchone()

            if previous:
                replaced.append(IMAGE_ROOT / CATALOG_FOLDER / previous["filename"])

            filename = save(CATALOG_FOLDER, media_type, content)
            db.execute(
                """
                INSERT INTO catalog_image_files VALUES (?, ?, ?, ?)
                ON CONFLICT(model_code, kind) DO UPDATE SET
                    media_type = excluded.media_type,
                    filename = excluded.filename
                """,
                (listing["model_code"], kind, media_type, filename),
            )

        for upload in product_images or []:
            media_type, content = read_device_photo(upload)
            filename = save(CATALOG_FOLDER, media_type, content)
            db.execute(
                """
                INSERT INTO catalog_gallery_images (model_code, media_type, filename)
                VALUES (?, ?, ?)
                """,
                (listing["model_code"], media_type, filename),
            )

    remove_files(replaced)
    return dict(listing)


if __name__ == "__main__":
    migrate()