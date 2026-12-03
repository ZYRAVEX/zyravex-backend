"""User search.

    GET /admin/users/search   administrators: every account, every field
    GET /directory/users      anyone holding the "Look up customers" task: read-only, no administrators

Search understands several words at once ("meera das"), and matches each word against the
person's name, username, email and phone number. Phone numbers match however they are typed
("+91 98765-00002", "9876500002"). A plain number also matches the user id.
"""

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from backend.api.access import requires
from backend.api.device_workflow import AdminOnly, connection

router = APIRouter(tags=["User directory"])

NAME = "lower(coalesce(first_name, '') || ' ' || coalesce(last_name, ''))"
PHONE = "replace(replace(replace(replace(replace(coalesce(mobile, ''), '+', ''), ' ', ''), '-', ''), '(', ''), ')', '')"
DISABLED = "EXISTS(SELECT 1 FROM disabled_accounts WHERE user_id = users.id)"
MAX_WORDS = 6


def like(text: str) -> str:
    """A safe LIKE pattern: the visitor's text is matched literally, never as a wildcard."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def build_filter(q: str, role: str, status: str, hide_admins: bool) -> tuple[str, list]:
    clauses, args = [], []
    for word in q.lower().split()[:MAX_WORDS]:
        parts = [f"{NAME} LIKE ? ESCAPE '\\'", "lower(coalesce(username, '')) LIKE ? ESCAPE '\\'",
                 "lower(coalesce(email, '')) LIKE ? ESCAPE '\\'"]
        args += [like(word)] * 3
        digits = re.sub(r"\D", "", word)
        if digits and len(digits) >= 2:
            parts.append(f"{PHONE} LIKE ? ESCAPE '\\'")
            args.append(like(digits))
        if word.isdigit() and len(word) <= 12:
            parts.append("users.id = ?")
            args.append(int(word))
        clauses.append("(" + " OR ".join(parts) + ")")
    if role:
        clauses.append("role = ?")
        args.append(role)
    if status == "active":
        clauses.append(f"NOT {DISABLED}")
    elif status == "disabled":
        clauses.append(DISABLED)
    if hide_admins:
        clauses.append("role != 'superadmin'")
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", args


def full_name(row) -> str:
    return " ".join(p for p in (row["first_name"], row["last_name"]) if p) or row["username"] or row["email"] or f"User {row['id']}"


def search_users(db, q: str = "", role: str = "", status: str = "", limit: int = 50, offset: int = 0,
                 *, admin_view: bool = False) -> dict:
    where, args = build_filter(q.strip(), role, status, hide_admins=not admin_view)
    total = db.execute(f"SELECT COUNT(*) FROM users{where}", args).fetchone()[0]
    rows = db.execute(
        f"""
        SELECT id, first_name, last_name, username, email, mobile, role, account_scope, organization_id,
               created_at, {DISABLED} AS disabled
        FROM users{where} ORDER BY id LIMIT ? OFFSET ?
        """, [*args, limit, offset]).fetchall()
    roles: dict[int, list] = {}
    if rows:
        marks = ",".join("?" * len(rows))
        for r in db.execute(
            f"""
            SELECT m.user_id, r.id, r.name, r.dashboard_mode
            FROM workflow_role_members AS m JOIN workflow_roles AS r ON r.id = m.role_id
            WHERE m.user_id IN ({marks}) ORDER BY r.name
            """, [row["id"] for row in rows]):
            roles.setdefault(r["user_id"], []).append({"id": r["id"], "name": r["name"], "dashboard_mode": r["dashboard_mode"]})
    users = []
    for row in rows:
        record = {k: row[k] for k in ("id", "first_name", "last_name", "username", "email", "mobile", "role", "created_at")}
        record.update(name=full_name(row), disabled=bool(row["disabled"]), workflow_roles=roles.get(row["id"], []))
        if admin_view:
            record.update(account_scope=row["account_scope"], organization_id=row["organization_id"])
        users.append(record)
    result = {"total": total, "limit": limit, "offset": offset, "users": users}
    if admin_view:
        result["account_roles"] = [r[0] for r in db.execute("SELECT DISTINCT role FROM users WHERE role IS NOT NULL ORDER BY role")]
    return result


Query_q = Annotated[str, Query(max_length=100)]
Query_limit = Annotated[int, Query(ge=1, le=100)]
Query_offset = Annotated[int, Query(ge=0, le=10**7)]


@router.get("/admin/users/search", dependencies=AdminOnly)
def admin_search(q: Query_q = "", role: Annotated[str, Query(max_length=40)] = "",
                 status: Literal["", "active", "disabled"] = "", limit: Query_limit = 50,
                 offset: Query_offset = 0) -> dict:
    with connection() as db:
        return search_users(db, q, role, status, limit, offset, admin_view=True)


@router.get("/directory/users", dependencies=[requires("users.view")])
def staff_search(q: Query_q = "", status: Literal["", "active", "disabled"] = "",
                 limit: Query_limit = 50, offset: Query_offset = 0) -> dict:
    with connection() as db:
        return search_users(db, q, "", status, limit, offset, admin_view=False)
