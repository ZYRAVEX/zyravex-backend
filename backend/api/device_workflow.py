"""FastAPI router for Zyravex device registration, testing and publication."""

import sqlite3
from contextlib import closing, contextmanager
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Query, Response, UploadFile
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field

from backend.api.auth import current_user
from backend.api.image_storage import DEVICE_FOLDERS, IMAGE_ROOT, device_image_path, image_writes
from backend.api.roles import require_superadmin
from backend.database.init_db import DB_PATH

router = APIRouter(tags=["Device Workflow"])
SignedIn = Annotated[dict, Depends(current_user)]
# Built-in permissions are backed by code. Admins can add more "tasks" in the
# task_definitions table (see backend/api/tasks.py); those need no code change.
PERMISSIONS = ("device.register", "device.test", "catalog.publish", "catalog.edit", "support.handle", "security.unlock",
               "plans.edit", "subscriptions.manage", "users.view")
# Only these open the factory device workflow. Custom tasks never do.
DEVICE_PERMISSIONS = frozenset({"device.register", "device.test", "catalog.publish", "catalog.edit"})
PermissionKey = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9_.]*$")]
SQLITE_MAX = 2**63 - 1
RecordId = Annotated[int, Path(ge=1, le=SQLITE_MAX)]
AdminOnly = [Depends(require_superadmin)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Role(Input):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    # "extend" adds tools to the customer dashboard; "replace" swaps it for a work dashboard.
    dashboard_mode: Literal["extend", "replace"] = "extend"


class Grants(Input):
    permissions: set[PermissionKey] = Field(max_length=100)


class Registration(Input):
    serial_number: str = Field(min_length=1, max_length=100)
    model_code: str = Field(min_length=1, max_length=80)


class TestResult(Input):
    passed: bool = Field(strict=True)
    notes: str = Field(max_length=2000, default="")


class Publication(Input):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(max_length=2000, default="")


def migrate_device_workflow() -> None:
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS workflow_roles (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE
                );
                CREATE TABLE IF NOT EXISTS workflow_role_permissions (
                    role_id INTEGER NOT NULL REFERENCES workflow_roles(id) ON DELETE CASCADE,
                    permission TEXT NOT NULL,
                    PRIMARY KEY (role_id, permission)
                );
                CREATE TABLE IF NOT EXISTS workflow_role_members (
                    role_id INTEGER NOT NULL REFERENCES workflow_roles(id) ON DELETE CASCADE,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    PRIMARY KEY (role_id, user_id)
                );
                CREATE INDEX IF NOT EXISTS workflow_members_by_user
                    ON workflow_role_members(user_id);
                CREATE TABLE IF NOT EXISTS factory_devices (
                    id INTEGER PRIMARY KEY,
                    serial_number TEXT NOT NULL UNIQUE,
                    model_code TEXT NOT NULL,
                    registered_by INTEGER NOT NULL REFERENCES users(id),
                    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    status TEXT NOT NULL DEFAULT 'pending_test'
                        CHECK(status IN ('pending_test','test_failed','test_passed','published'))
                );
                CREATE TABLE IF NOT EXISTS factory_device_images (
                    device_id INTEGER NOT NULL REFERENCES factory_devices(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL CHECK(kind IN ('pcb', 'enclosure', 'assembled')),
                    media_type TEXT NOT NULL CHECK(media_type IN ('image/jpeg', 'image/png')),
                    content BLOB NOT NULL CHECK(length(content) BETWEEN 1 AND 5242880),
                    PRIMARY KEY (device_id, kind)
                );
                CREATE TABLE IF NOT EXISTS factory_device_tests (
                    id INTEGER PRIMARY KEY,
                    device_id INTEGER NOT NULL REFERENCES factory_devices(id),
                    passed INTEGER NOT NULL CHECK(passed IN (0,1)),
                    notes TEXT NOT NULL,
                    tested_by INTEGER NOT NULL REFERENCES users(id),
                    tested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS factory_tests_by_device
                    ON factory_device_tests(device_id, id);
                CREATE TABLE IF NOT EXISTS catalog_products (
                    model_code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    approved_device_id INTEGER NOT NULL REFERENCES factory_devices(id),
                    published_by INTEGER NOT NULL REFERENCES users(id),
                    published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)


@contextmanager
def connection(*, write: bool = False):
    mode = "rw" if write else "ro"
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=" + mode, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def known_permissions(db: sqlite3.Connection) -> set[str]:
    """Built-in permissions plus every active task an admin has defined."""
    keys = set(PERMISSIONS)
    try:
        keys |= {row[0] for row in db.execute("SELECT key FROM task_definitions WHERE is_active = 1")}
    except sqlite3.OperationalError:
        pass  # platform migration has not run yet
    return keys


def has_device_access(db: sqlite3.Connection, user_id: int) -> bool:
    return bool(permissions_for(db, user_id) & DEVICE_PERMISSIONS)


def permissions_for(db: sqlite3.Connection, user_id: int) -> set[str]:
    user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        return set()
    known = known_permissions(db)
    if user["role"] == "superadmin":
        return known
    return {
        row["permission"]
        for row in db.execute("""
            SELECT DISTINCT grants.permission
            FROM workflow_role_members AS members
            JOIN workflow_role_permissions AS grants ON grants.role_id = members.role_id
            WHERE members.user_id = ?
        """, (user_id,))
    }.intersection(known)


def require_permission(db, user, permission):
    if permission not in permissions_for(db, user["id"]):
        raise HTTPException(403, "Permission required: " + permission)


def role_record(db, role_id):
    role = db.execute(
        "SELECT id, name, description, dashboard_mode FROM workflow_roles WHERE id = ?", (role_id,)
    ).fetchone()
    if role is None:
        raise HTTPException(404, "Role not found.")
    return {
        **dict(role),
        "permissions": [row[0] for row in db.execute(
            "SELECT permission FROM workflow_role_permissions WHERE role_id = ? ORDER BY permission",
            (role_id,),
        )],
        "member_ids": [row[0] for row in db.execute(
            "SELECT user_id FROM workflow_role_members WHERE role_id = ? ORDER BY user_id",
            (role_id,),
        )],
    }


@router.get("/device-workflow/capabilities")
def capabilities(user: SignedIn):
    with connection() as db:
        return {"permissions": sorted(permissions_for(db, user["id"]))}


@router.get("/admin/workflow-roles", dependencies=AdminOnly)
def list_roles():
    with connection() as db:
        tasks = [dict(row) for row in db.execute(
            "SELECT key, label, description, view, builtin FROM task_definitions WHERE is_active = 1 ORDER BY sort_order, label"
        )]
        return {
            "available_permissions": [task["key"] for task in tasks] or list(PERMISSIONS),
            "available_tasks": tasks,
            "roles": [
                role_record(db, row[0])
                for row in db.execute("SELECT id FROM workflow_roles ORDER BY name")
            ],
        }


@router.post("/admin/workflow-roles", status_code=201, dependencies=AdminOnly)
def create_role(body: Role):
    with connection(write=True) as db:
        role = db.execute("""
            INSERT INTO workflow_roles(name, description, dashboard_mode) VALUES (?, ?, ?)
            ON CONFLICT(name) DO NOTHING RETURNING id
        """, (body.name, body.description, body.dashboard_mode)).fetchone()
        if role is None:
            raise HTTPException(409, "A role with that name exists.")
        return role_record(db, role["id"])


@router.put("/admin/workflow-roles/{role_id}", dependencies=AdminOnly)
def update_role(role_id: RecordId, body: Role):
    with connection(write=True) as db:
        role_record(db, role_id)
        try:
            db.execute(
                "UPDATE workflow_roles SET name = ?, description = ?, dashboard_mode = ? WHERE id = ?",
                (body.name, body.description, body.dashboard_mode, role_id),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "A role with that name exists.") from exc
        return role_record(db, role_id)


@router.delete("/admin/workflow-roles/{role_id}", status_code=204, dependencies=AdminOnly)
def delete_role(role_id: RecordId):
    with connection(write=True) as db:
        role_record(db, role_id)
        db.execute("DELETE FROM workflow_roles WHERE id = ?", (role_id,))


@router.put("/admin/workflow-roles/{role_id}/permissions", dependencies=AdminOnly)
def set_permissions(role_id: RecordId, body: Grants):
    with connection(write=True) as db:
        role_record(db, role_id)
        unknown = body.permissions - known_permissions(db)
        if unknown:
            raise HTTPException(422, "Unknown task: " + ", ".join(sorted(unknown)))
        db.execute("DELETE FROM workflow_role_permissions WHERE role_id = ?", (role_id,))
        db.executemany(
            "INSERT INTO workflow_role_permissions(role_id, permission) VALUES (?, ?)",
            ((role_id, permission) for permission in body.permissions),
        )
        return role_record(db, role_id)


@router.put("/admin/workflow-roles/{role_id}/members/{user_id}", status_code=204, dependencies=AdminOnly)
def assign_role(role_id: RecordId, user_id: RecordId):
    with connection(write=True) as db:
        role_record(db, role_id)
        if db.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
            raise HTTPException(404, "User not found.")
        db.execute("""
            INSERT INTO workflow_role_members(role_id, user_id) VALUES (?, ?)
            ON CONFLICT(role_id, user_id) DO NOTHING
        """, (role_id, user_id))


@router.delete("/admin/workflow-roles/{role_id}/members/{user_id}", status_code=204, dependencies=AdminOnly)
def remove_role(role_id: RecordId, user_id: RecordId):
    with connection(write=True) as db:
        role_record(db, role_id)
        db.execute(
            "DELETE FROM workflow_role_members WHERE role_id = ? AND user_id = ?",
            (role_id, user_id),
        )


def device_record(db, device_id):
    device = db.execute("SELECT * FROM factory_devices WHERE id = ?", (device_id,)).fetchone()
    if device is None:
        raise HTTPException(404, "Device not found.")
    return device


@router.get("/device-workflow/devices")
def list_devices(user: SignedIn, limit: Annotated[int, Query(ge=1, le=100)] = 25,
                 offset: Annotated[int, Query(ge=0, le=SQLITE_MAX)] = 0):
    with connection() as db:
        if not has_device_access(db, user["id"]):
            raise HTTPException(403, "Device workflow access required.")
        return [dict(row) for row in db.execute(
            "SELECT * FROM factory_devices ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
        )]


def insert_device(db, body, user_id):
    device = db.execute("""
        INSERT INTO factory_devices(serial_number, model_code, registered_by)
        VALUES (?, ?, ?)
        ON CONFLICT(serial_number) DO NOTHING RETURNING *
    """, (body.serial_number, body.model_code, user_id)).fetchone()
    if device is None:
        raise HTTPException(409, "That serial number is already registered.")
    return dict(device)


@router.post("/device-workflow/devices", status_code=201)
def register_device(body: Registration, user: SignedIn):
    with connection(write=True) as db:
        require_permission(db, user, "device.register")
        return insert_device(db, body, user["id"])


def read_device_photo(upload: UploadFile) -> tuple[str, bytes]:
    limit = 5 * 1024 * 1024
    content = upload.file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "Each image must be 5 MiB or smaller.")
    try:
        with Image.open(BytesIO(content), formats=["JPEG", "PNG"]) as image:
            if image.width * image.height > 20_000_000:
                raise HTTPException(422, "Each image must be 20 megapixels or smaller.")
            media_type = Image.MIME[image.format]
            image.verify()
        with Image.open(BytesIO(content), formats=["JPEG", "PNG"]) as image:
            image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Upload a valid JPEG or PNG image.") from exc
    return media_type, content


@router.post("/device-workflow/devices/with-images", status_code=201)
def register_device_with_images(
    user: SignedIn,
    serial_number: Annotated[str, Form(min_length=1, max_length=100)],
    model_code: Annotated[str, Form(min_length=1, max_length=80)],
    pcb_image: Annotated[UploadFile | None, File()] = None,
    enclosure_image: Annotated[UploadFile | None, File()] = None,
    assembled_image: Annotated[UploadFile | None, File()] = None,
):
    with connection() as db:
        require_permission(db, user, "device.register")
    if not serial_number.strip() or not model_code.strip():
        raise HTTPException(422, "Enter a serial number and model code.")
    body = Registration(serial_number=serial_number, model_code=model_code)
    photos = [
        (kind, *read_device_photo(upload))
        for kind, upload in (
            ("pcb", pcb_image), ("enclosure", enclosure_image), ("assembled", assembled_image)
        )
        if upload is not None
    ]

    with image_writes() as save, connection(write=True) as db:
        require_permission(db, user, "device.register")
        device = insert_device(db, body, user["id"])
        for kind, media_type, content in photos:
            filename = save(DEVICE_FOLDERS[kind], media_type, content)
            db.execute(
                "INSERT INTO factory_device_image_files VALUES (?, ?, ?, ?)",
                (device["id"], kind, media_type, filename),
            )
        return {**device, "images": [photo[0] for photo in photos]}


@router.get("/device-workflow/devices/{device_id}/images/{kind}")
def get_device_photo(device_id: RecordId, kind: Literal["pcb", "enclosure", "assembled"], user: SignedIn):
    with connection() as db:
        if not has_device_access(db, user["id"]):
            raise HTTPException(403, "Device workflow access required.")
        image = db.execute("""
            SELECT filename, media_type FROM factory_device_image_files
            WHERE device_id = ? AND kind = ?
        """, (device_id, kind)).fetchone()
    if image is None:
        raise HTTPException(404, "Device image not found.")
    try:
        content = device_image_path(kind, image["filename"]).read_bytes()
    except FileNotFoundError as exc:
        raise HTTPException(404, "Device image file is missing.") from exc
    return Response(
        content, media_type=image["media_type"],
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/device-workflow/devices/{device_id}/tests")
def list_tests(device_id: RecordId, user: SignedIn):
    with connection() as db:
        if not has_device_access(db, user["id"]):
            raise HTTPException(403, "Device workflow access required.")
        device_record(db, device_id)
        return [dict(row) for row in db.execute(
            "SELECT * FROM factory_device_tests WHERE device_id = ? ORDER BY id DESC",
            (device_id,),
        )]


@router.post("/device-workflow/devices/{device_id}/tests", status_code=201)
def record_test(device_id: RecordId, body: TestResult, user: SignedIn):
    with connection(write=True) as db:
        require_permission(db, user, "device.test")
        device = device_record(db, device_id)
        if device["status"] == "published":
            raise HTTPException(409, "This device has already been used for publication.")
        test = db.execute("""
            INSERT INTO factory_device_tests(device_id, passed, notes, tested_by)
            VALUES (?, ?, ?, ?) RETURNING *
        """, (device_id, body.passed, body.notes, user["id"])).fetchone()
        status = "test_passed" if body.passed else "test_failed"
        db.execute("UPDATE factory_devices SET status = ? WHERE id = ?", (status, device_id))
        return {**dict(test), "passed": body.passed, "device_status": status}


@router.post("/device-workflow/devices/{device_id}/publish", status_code=201)
def publish_product(device_id: RecordId, body: Publication, user: SignedIn):
    with connection(write=True) as db:
        require_permission(db, user, "catalog.publish")
        device = device_record(db, device_id)
        if device["status"] != "test_passed":
            raise HTTPException(409, "Publication requires a passing device test.")
        product = db.execute("""
            INSERT INTO catalog_products(model_code, name, description, approved_device_id, published_by)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(model_code) DO NOTHING
            RETURNING model_code, name, description, published_at
        """, (device["model_code"], body.name, body.description, device_id, user["id"])).fetchone()
        if product is None:
            raise HTTPException(409, "This model is already published.")
        db.execute("UPDATE factory_devices SET status = 'published' WHERE id = ?", (device_id,))
        return dict(product)


@router.get("/catalog/products")
def list_catalog(limit: Annotated[int, Query(ge=1, le=100)] = 25,
                 offset: Annotated[int, Query(ge=0, le=SQLITE_MAX)] = 0):
    with connection() as db:
        products = [dict(row) for row in db.execute("""
            SELECT model_code, name, description, price_minor, published_at
            FROM catalog_products ORDER BY model_code LIMIT ? OFFSET ?
        """, (limit, offset))]
        for product in products:
            product["images"] = [
                row["kind"] for row in db.execute(
                    "SELECT kind FROM catalog_image_files WHERE model_code=? ORDER BY kind",
                    (product["model_code"],),
                )
            ]
        return products


@router.get("/catalog/product-image")
def catalog_image(
    model_code: Annotated[str, Query(min_length=1, max_length=80)],
    kind: Literal["pcb", "enclosure", "assembled"],
):
    with connection() as db:
        image = db.execute("""
            SELECT files.filename, files.media_type
            FROM catalog_image_files AS files
            JOIN catalog_products USING (model_code)
            WHERE files.model_code=? AND files.kind=?
        """, (model_code, kind)).fetchone()
        if image is None:
            raise HTTPException(404, "Catalog image not found.")
        try:
            content = (IMAGE_ROOT / "catalog_products" / image["filename"]).read_bytes()
        except FileNotFoundError as exc:
            raise HTTPException(404, "Catalog image file is missing.") from exc
    return Response(content, media_type=image["media_type"],
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})



if __name__ == "__main__":
    migrate_device_workflow()
