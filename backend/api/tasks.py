"""The task pipeline.

An administrator defines TASKS (what people may do), groups them into ROLES, and
assigns people to roles. They can also hand out WORK ITEMS (a concrete job for a
role or a person). The dashboard each person sees is computed here, on the server,
from that data: the web app never hard-codes who gets which tabs.

    GET /workspace/manifest   tabs, tasks and mode for the signed-in user
    GET /workspace/work       work items assigned to me or to one of my roles
    PUT /workspace/work/{id}/status
    /admin/tasks/...          admin: task catalogue and work items
"""

import hashlib
import json
import re
import sqlite3
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, Field, StrictBool

from backend.api.auth import current_user
from backend.api.roles import require_superadmin
from backend.api.device_workflow import (
    AdminOnly, DEVICE_PERMISSIONS, Input, PERMISSIONS, RecordId, SignedIn, connection, permissions_for,
)
from backend.services.settings import maintenance_state

router = APIRouter(tags=["Tasks and workspace"])
Status = Literal["todo", "in_progress", "done"]
SECRET_COLUMN = re.compile(r"password|hash|secret|token|salt", re.I)


def _admin_user(user: Annotated[dict, Depends(current_user)]) -> dict:
    require_superadmin(user)
    return user


# The signed-in superadmin (their id is recorded on the work they create).
AdminOnlyUser = Annotated[dict, Depends(_admin_user)]

# Dashboard tabs. `view` keys must exist in webapp/pages/dashboard/index.js.
TAB_LABELS = {
    "overview": "Overview", "work": "My work", "cameras": "Live cameras", "devices": "My devices",
    "health": "Device health", "subscriptions": "Subscriptions", "recordings": "Recordings",
    "profile": "My profile", "fleet": "Device operations", "server": "Server health", "users": "Users",
    "roles": "Roles", "tasks": "Tasks", "plans": "Subscription plans", "subs": "Customer subscriptions",
    "maintenance": "Maintenance", "database": "Database", "logs": "Server terminal",
    "support": "Support", "catalog": "Product catalog",
}
# What a tab is called for someone who isn't an administrator.
STAFF_LABELS = {"users": "Customer lookup", "support": "Complaint tickets"}
ADMIN_TABS = ["overview", "profile", "support", "fleet", "catalog", "users", "roles", "tasks", "plans", "subs",
              "health", "server", "maintenance", "database", "logs"]
# The sidebar groups admin tabs under small headings.
ADMIN_GROUPS = {
    "overview": "", "profile": "", "support": "Operations", "fleet": "Operations", "catalog": "Operations",
    "users": "People and access", "roles": "People and access", "tasks": "People and access",
    "plans": "Business", "subs": "Business",
    "health": "System", "server": "System", "maintenance": "System", "database": "System", "logs": "System",
}
CONSUMER_TABS = ["overview", "cameras", "devices", "health", "subscriptions", "recordings", "profile"]
# Tool tabs a task can open, in the order they appear.
TOOL_ORDER = ["support", "fleet", "plans", "subs", "users"]


def tab_label(key: str, mode: str) -> str:
    if key == "users" and mode != "admin":
        return STAFF_LABELS["users"]          # delegated read-only lookup
    if key == "support" and mode == "staff":
        return STAFF_LABELS["support"]
    return TAB_LABELS[key]


# ---- helpers ---------------------------------------------------------------

def my_roles(db, user_id: int) -> list[dict]:
    return [dict(r) for r in db.execute(
        """
        SELECT r.id, r.name, r.description, r.dashboard_mode
        FROM workflow_role_members AS m JOIN workflow_roles AS r ON r.id = m.role_id
        WHERE m.user_id = ? ORDER BY r.name
        """, (user_id,))]


def open_work_count(db, user_id: int) -> int:
    return db.execute(
        """
        SELECT COUNT(*) FROM work_items
        WHERE status != 'done' AND (user_id = ? OR role_id IN
              (SELECT role_id FROM workflow_role_members WHERE user_id = ?))
        """, (user_id, user_id)).fetchone()[0]


def has_any_work(db, user_id: int) -> bool:
    return db.execute(
        "SELECT 1 FROM work_items WHERE user_id = ? LIMIT 1", (user_id,)).fetchone() is not None


def display_name(row: dict) -> str:
    full = " ".join(p for p in (row.get("first_name"), row.get("last_name")) if p)
    return full or row.get("username") or row.get("email") or f"User {row.get('id')}"


def build_manifest(db, user: dict) -> dict:
    from backend.api.support import can_handle_support

    row = dict(db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone())
    # Never send secrets to the browser, even if a future migration adds such a column.
    account = {k: v for k, v in row.items() if not SECRET_COLUMN.search(k)}
    grants = permissions_for(db, user["id"])
    roles = my_roles(db, user["id"])
    is_admin = account["role"] == "superadmin"
    replaced = any(r["dashboard_mode"] == "replace" for r in roles)
    can_support = can_handle_support(db, user)

    tasks = [dict(r) for r in db.execute(
        "SELECT key, label, description, view FROM task_definitions WHERE is_active = 1 ORDER BY sort_order, label"
    ) if r["key"] in grants]
    # Each granted task opens a tab. Add a task, assign it, and the tab appears: no code change.
    tool_views = {t["view"] for t in tasks if t["view"] in TOOL_ORDER}
    if can_support:
        tool_views.add("support")
    tools = [v for v in TOOL_ORDER if v in tool_views]

    if is_admin:
        mode, keys = "admin", list(ADMIN_TABS)
    elif account["role"] == "consumer" and not replaced:
        mode, keys = "consumer", list(CONSUMER_TABS)
        if roles or has_any_work(db, user["id"]):
            keys.insert(1, "work")
        keys += [t for t in tools if t != "support"]
        keys.append("support")  # customers can always open a ticket
    else:
        # Staff: the customer dashboard is replaced by a work dashboard built from their tasks.
        mode, keys = "staff", ["overview", "work", *tools, "profile"]
    if "catalog" not in keys:
        keys.append("catalog")

    open_work = open_work_count(db, user["id"])
    tabs = []
    for key in dict.fromkeys(keys):  # de-duplicate, keep order
        tab = {"key": key, "label": tab_label(key, mode)}
        if mode == "admin":
            tab["group"] = ADMIN_GROUPS.get(key, "")
        if key == "work":
            tab["badge"] = open_work
        tabs.append(tab)

    # The version changes only when access changes (not when a badge count does),
    # so the web app knows when to rebuild the sidebar.
    version = hashlib.sha256(json.dumps({
        "mode": mode, "tabs": [t["key"] for t in tabs], "grants": sorted(grants),
        "roles": [(r["id"], r["name"], r["dashboard_mode"]) for r in roles], "support": can_support,
        "tasks": [(t["key"], t["label"]) for t in tasks],
    }, sort_keys=True).encode()).hexdigest()[:16]

    maintenance = maintenance_state()
    return {
        "version": version,
        "mode": mode,
        "account": {**account, "display_name": display_name(account)},
        "tabs": tabs,
        "grants": sorted(grants),
        "tasks": tasks,
        "roles": roles,
        "support": can_support,
        "open_work": open_work,
        "maintenance": {"enabled": maintenance["enabled"], "message": maintenance["message"]},
    }


@router.get("/workspace/manifest")
def workspace_manifest(user: SignedIn, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    with connection() as db:
        return build_manifest(db, user)


# ---- work items ------------------------------------------------------------

class WorkBody(Input):
    title: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)
    task_key: str | None = Field(default=None, max_length=60)
    role_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    user_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    due_at: AwareDatetime | None = None
    status: Status = "todo"


class StatusBody(Input):
    status: Status


WORK_SELECT = """
    SELECT w.id, w.title, w.description, w.task_key, t.label AS task_label,
           w.role_id, r.name AS role_name, w.user_id,
           COALESCE(NULLIF(trim(coalesce(u.first_name,'') || ' ' || coalesce(u.last_name,'')), ''), u.username, u.email) AS user_name,
           w.status, w.due_at, w.created_at, w.updated_at, w.completed_at,
           COALESCE(NULLIF(trim(coalesce(c.first_name,'') || ' ' || coalesce(c.last_name,'')), ''), c.username, c.email) AS completed_by_name
    FROM work_items AS w
    LEFT JOIN task_definitions AS t ON t.key = w.task_key
    LEFT JOIN workflow_roles AS r ON r.id = w.role_id
    LEFT JOIN users AS u ON u.id = w.user_id
    LEFT JOIN users AS c ON c.id = w.completed_by
"""


def check_assignment(db, body: WorkBody) -> None:
    if (body.role_id is None) == (body.user_id is None):
        raise HTTPException(422, "Assign the work to either a role or a person.")
    if body.role_id is not None and db.execute(
            "SELECT 1 FROM workflow_roles WHERE id = ?", (body.role_id,)).fetchone() is None:
        raise HTTPException(422, "That role does not exist.")
    if body.user_id is not None and db.execute(
            "SELECT 1 FROM users WHERE id = ? AND id NOT IN (SELECT user_id FROM disabled_accounts)",
            (body.user_id,)).fetchone() is None:
        raise HTTPException(422, "That person does not exist or is deactivated.")
    if body.task_key is not None and db.execute(
            "SELECT 1 FROM task_definitions WHERE key = ?", (body.task_key,)).fetchone() is None:
        raise HTTPException(422, "That task does not exist.")


def work_by_id(db, work_id: int) -> dict:
    row = db.execute(WORK_SELECT + " WHERE w.id = ?", (work_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Work item not found.")
    return dict(row)


@router.get("/admin/tasks/work", dependencies=AdminOnly)
def admin_work() -> list[dict]:
    with connection() as db:
        return [dict(r) for r in db.execute(
            WORK_SELECT + " ORDER BY (w.status = 'done'), w.id DESC LIMIT 500")]


@router.post("/admin/tasks/work", status_code=201)
def create_work(body: WorkBody, admin: AdminOnlyUser) -> dict:
    now = int(time.time())
    with connection(write=True) as db:
        check_assignment(db, body)
        created = db.execute(
            """
            INSERT INTO work_items(title, description, task_key, role_id, user_id, status, due_at,
                                   created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'todo', ?, ?, ?, ?)
            """,
            (body.title, body.description, body.task_key, body.role_id, body.user_id,
             int(body.due_at.timestamp()) if body.due_at else None, admin["id"], now, now),
        )
        return work_by_id(db, created.lastrowid)


@router.put("/admin/tasks/work/{work_id}")
def update_work(work_id: RecordId, body: WorkBody, admin: AdminOnlyUser) -> dict:
    now = int(time.time())
    with connection(write=True) as db:
        work_by_id(db, work_id)
        check_assignment(db, body)
        done = body.status == "done"
        db.execute(
            """
            UPDATE work_items SET title = ?, description = ?, task_key = ?, role_id = ?, user_id = ?,
                status = ?, due_at = ?, updated_at = ?,
                completed_by = CASE WHEN ? THEN COALESCE(completed_by, ?) ELSE NULL END,
                completed_at = CASE WHEN ? THEN COALESCE(completed_at, ?) ELSE NULL END
            WHERE id = ?
            """,
            (body.title, body.description, body.task_key, body.role_id, body.user_id, body.status,
             int(body.due_at.timestamp()) if body.due_at else None, now, done, admin["id"], done, now, work_id),
        )
        return work_by_id(db, work_id)


@router.delete("/admin/tasks/work/{work_id}", status_code=204, dependencies=AdminOnly)
def delete_work(work_id: RecordId) -> Response:
    with connection(write=True) as db:
        work_by_id(db, work_id)
        db.execute("DELETE FROM work_items WHERE id = ?", (work_id,))
    return Response(status_code=204)


@router.get("/workspace/work")
def my_work(user: SignedIn, response: Response) -> list[dict]:
    response.headers["Cache-Control"] = "no-store"
    with connection() as db:
        rows = db.execute(
            WORK_SELECT + """
            WHERE w.user_id = ? OR w.role_id IN (SELECT role_id FROM workflow_role_members WHERE user_id = ?)
            ORDER BY (w.status = 'done'), w.due_at IS NULL, w.due_at, w.id DESC LIMIT 300
            """, (user["id"], user["id"])).fetchall()
        return [dict(r) for r in rows]


@router.put("/workspace/work/{work_id}/status")
def set_my_work_status(work_id: RecordId, body: StatusBody, user: SignedIn) -> dict:
    now = int(time.time())
    done = body.status == "done"
    with connection(write=True) as db:
        item = work_by_id(db, work_id)
        mine = item["user_id"] == user["id"] or (
            item["role_id"] is not None and db.execute(
                "SELECT 1 FROM workflow_role_members WHERE role_id = ? AND user_id = ?",
                (item["role_id"], user["id"])).fetchone() is not None)
        if not mine:
            raise HTTPException(403, "This work item is not assigned to you.")
        db.execute(
            """
            UPDATE work_items SET status = ?, updated_at = ?,
                completed_by = CASE WHEN ? THEN ? ELSE NULL END,
                completed_at = CASE WHEN ? THEN ? ELSE NULL END
            WHERE id = ?
            """, (body.status, now, done, user["id"], done, now, work_id))
        return work_by_id(db, work_id)


# ---- task catalogue --------------------------------------------------------

class TaskBody(Input):
    label: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    sort_order: int = Field(default=100, ge=0, le=100000)
    is_active: StrictBool = True


class TaskCreate(TaskBody):
    key: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.]{2,59}$")


def task_row(db, key: str) -> dict:
    row = db.execute(
        "SELECT key, label, description, view, builtin, is_active, sort_order FROM task_definitions WHERE key = ?",
        (key,)).fetchone()
    if row is None:
        raise HTTPException(404, "Task not found.")
    return {**dict(row), "builtin": bool(row["builtin"]), "is_active": bool(row["is_active"])}


@router.get("/admin/tasks/definitions", dependencies=AdminOnly)
def task_definitions() -> list[dict]:
    with connection() as db:
        counts = dict(db.execute(
            "SELECT permission, COUNT(*) FROM workflow_role_permissions GROUP BY permission").fetchall())
        return [{**dict(r), "builtin": bool(r["builtin"]), "is_active": bool(r["is_active"]),
                 "roles_using": counts.get(r["key"], 0)}
                for r in db.execute("SELECT * FROM task_definitions ORDER BY sort_order, label")]


@router.post("/admin/tasks/definitions", status_code=201, dependencies=AdminOnly)
def create_task(body: TaskCreate) -> dict:
    with connection(write=True) as db:
        key = body.key or "task." + (re.sub(r"[^a-z0-9]+", "_", body.label.lower()).strip("_")[:40] or "custom")
        if key in PERMISSIONS or db.execute("SELECT 1 FROM task_definitions WHERE key = ?", (key,)).fetchone():
            if body.key:
                raise HTTPException(409, "A task with that key already exists.")
            n = 2
            while db.execute("SELECT 1 FROM task_definitions WHERE key = ?", (f"{key}_{n}",)).fetchone():
                n += 1
            key = f"{key}_{n}"
        db.execute(
            """
            INSERT INTO task_definitions(key, label, description, view, builtin, is_active, sort_order)
            VALUES (?, ?, ?, 'work', 0, ?, ?)
            """, (key, body.label, body.description, int(body.is_active), body.sort_order))
        return task_row(db, key)


@router.put("/admin/tasks/definitions/{key}", dependencies=AdminOnly)
def update_task(key: str, body: TaskBody) -> dict:
    with connection(write=True) as db:
        current = task_row(db, key)
        if current["builtin"] and not body.is_active:
            raise HTTPException(409, "Built-in tasks cannot be switched off.")
        db.execute(
            "UPDATE task_definitions SET label = ?, description = ?, sort_order = ?, is_active = ? WHERE key = ?",
            (body.label, body.description, body.sort_order, int(body.is_active), key))
        return task_row(db, key)


@router.delete("/admin/tasks/definitions/{key}", status_code=204, dependencies=AdminOnly)
def delete_task(key: str) -> Response:
    with connection(write=True) as db:
        if task_row(db, key)["builtin"]:
            raise HTTPException(409, "Built-in tasks cannot be deleted.")
        db.execute("DELETE FROM workflow_role_permissions WHERE permission = ?", (key,))
        db.execute("DELETE FROM task_definitions WHERE key = ?", (key,))
    return Response(status_code=204)

