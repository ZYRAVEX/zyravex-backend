"""End-to-end tests for plans, the task pipeline, live role changes and maintenance mode.

They run the real app against a TEMPORARY COPY of database/data/zyravex.sqlite3, so your
data is never touched. Run on their own:  python -m pytest backend/test/test_platform.py
(the database path is chosen when the app is first imported, so don't mix this file into
a session that already imported the app against the real database).
"""

import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]  # the folder that contains backend/
sys.path.insert(0, str(ROOT))

SOURCE_DB = Path(__file__).resolve().parents[1] / "database" / "data" / "zyravex.sqlite3"
WORK_DIR = tempfile.mkdtemp(prefix="zyravex-test-")
TEST_DB = Path(WORK_DIR) / "test.sqlite3"
shutil.copy(SOURCE_DB, TEST_DB)
os.environ["ZYRAVEX_DB_PATH"] = str(TEST_DB)

from fastapi.testclient import TestClient  # noqa: E402

from backend.services.create_superadmin import hash_password  # noqa: E402

PASSWORD = "Correct-Horse-Battery-9"
ADMIN, MAKER, CUSTOMER = "akarshanghosh28@gmail.com", "test1234@gmail.com", "demo.consumer@example.com"


@pytest.fixture(scope="module")
def client():
    with closing(sqlite3.connect(TEST_DB)) as db, db:
        for email in (ADMIN, MAKER, CUSTOMER):
            db.execute("UPDATE users SET password_hash = ? WHERE email = ?", (hash_password(PASSWORD), email))
        db.execute("DELETE FROM login_device_state")
        db.execute("DELETE FROM login_account_state")
    from backend.main import app

    with TestClient(app) as c:
        yield c


def sign_in(client, email) -> dict:
    client.cookies.clear()
    response = client.post("/auth/login", json={"identifier": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture(scope="module")
def tokens(client):
    return {"admin": sign_in(client, ADMIN), "maker": sign_in(client, MAKER), "customer": sign_in(client, CUSTOMER)}


def manifest(client, headers):
    response = client.get("/workspace/manifest", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def tab_keys(m):
    return [t["key"] for t in m["tabs"]]


def role_id(client, tokens, name):
    roles = client.get("/admin/workflow-roles", headers=tokens["admin"]).json()["roles"]
    return next(r["id"] for r in roles if r["name"].lower() == name.lower())


# ---- migration -------------------------------------------------------------

def test_migration_seeds_defaults(client, tokens):
    plans = client.get("/plans").json()
    assert [p["slug"] for p in plans] == ["free", "plus", "pro", "business"]
    assert next(p for p in plans if p["slug"] == "plus")["is_popular"] is True
    roles = client.get("/admin/workflow-roles", headers=tokens["admin"]).json()
    manufacturer = next(r for r in roles["roles"] if r["name"] == "Manufacturer")
    assert manufacturer["dashboard_mode"] == "replace"
    assert {t["key"] for t in roles["available_tasks"]} >= {"device.register", "support.handle"}


# ---- manufacturer dashboard replaces the customer dashboard -----------------

def test_manufacturer_gets_work_dashboard_not_customer(client, tokens):
    m = manifest(client, tokens["maker"])
    assert m["mode"] == "staff"
    keys = tab_keys(m)
    assert not {"cameras", "devices", "subscriptions", "recordings"} & set(keys)
    assert {"overview", "work", "fleet", "profile"} <= set(keys)
    assert {t["key"] for t in m["tasks"]} == {"device.register", "device.test", "catalog.edit", "catalog.publish"}


def test_customer_keeps_customer_dashboard(client, tokens):
    m = manifest(client, tokens["customer"])
    assert m["mode"] == "consumer"
    assert {"cameras", "devices", "subscriptions", "recordings", "support"} <= set(tab_keys(m))
    assert "fleet" not in tab_keys(m) and "work" not in tab_keys(m)


def test_admin_sees_every_admin_tab(client, tokens):
    m = manifest(client, tokens["admin"])
    assert m["mode"] == "admin"
    assert {"users", "roles", "tasks", "plans", "maintenance", "fleet"} <= set(tab_keys(m))


# ---- assigning a role changes the user's access live ------------------------

def test_assigning_and_removing_a_role_changes_the_manifest(client, tokens):
    before = manifest(client, tokens["customer"])
    rid = role_id(client, tokens, "Manufacturer")
    assert client.put(f"/admin/workflow-roles/{rid}/members/{before['account']['id']}", headers=tokens["admin"]).status_code == 204
    after = manifest(client, tokens["customer"])
    assert after["version"] != before["version"]          # the web app sees "access changed"
    assert after["mode"] == "staff" and "cameras" not in tab_keys(after)
    assert client.get("/device-workflow/devices", headers=tokens["customer"]).status_code == 200
    client.delete(f"/admin/workflow-roles/{rid}/members/{before['account']['id']}", headers=tokens["admin"])
    restored = manifest(client, tokens["customer"])
    assert restored["version"] == before["version"] and restored["mode"] == "consumer"
    assert client.get("/device-workflow/devices", headers=tokens["customer"]).status_code == 403


def test_role_dashboard_mode_is_editable_without_code(client, tokens):
    created = client.post("/admin/workflow-roles", headers=tokens["admin"],
                          json={"name": "Installer", "description": "Fits cameras", "dashboard_mode": "extend"})
    assert created.status_code == 201
    rid = created.json()["id"]
    client.put(f"/admin/workflow-roles/{rid}/permissions", headers=tokens["admin"], json={"permissions": ["device.test"]})
    uid = manifest(client, tokens["customer"])["account"]["id"]
    client.put(f"/admin/workflow-roles/{rid}/members/{uid}", headers=tokens["admin"])
    extended = manifest(client, tokens["customer"])
    assert extended["mode"] == "consumer" and "fleet" in tab_keys(extended) and "cameras" in tab_keys(extended)
    client.put(f"/admin/workflow-roles/{rid}", headers=tokens["admin"],
               json={"name": "Installer", "description": "Fits cameras", "dashboard_mode": "replace"})
    replaced = manifest(client, tokens["customer"])
    assert replaced["mode"] == "staff" and "cameras" not in tab_keys(replaced)
    assert client.delete(f"/admin/workflow-roles/{rid}", headers=tokens["admin"]).status_code == 204
    assert manifest(client, tokens["customer"])["mode"] == "consumer"


# ---- custom tasks (no code change) -----------------------------------------

def test_custom_task_flows_through_roles_to_the_dashboard(client, tokens):
    task = client.post("/admin/tasks/definitions", headers=tokens["admin"],
                       json={"label": "Quality review", "description": "Check finished units"})
    assert task.status_code == 201
    key = task.json()["key"]
    assert key.startswith("task.") and task.json()["builtin"] is False
    role = client.post("/admin/workflow-roles", headers=tokens["admin"], json={"name": "QA", "dashboard_mode": "extend"}).json()
    assert client.put(f"/admin/workflow-roles/{role['id']}/permissions", headers=tokens["admin"],
                      json={"permissions": [key]}).status_code == 200
    assert client.put(f"/admin/workflow-roles/{role['id']}/permissions", headers=tokens["admin"],
                      json={"permissions": ["nope.nothing"]}).status_code == 422
    uid = manifest(client, tokens["customer"])["account"]["id"]
    client.put(f"/admin/workflow-roles/{role['id']}/members/{uid}", headers=tokens["admin"])
    m = manifest(client, tokens["customer"])
    assert key in m["grants"] and any(t["key"] == key for t in m["tasks"])
    # A custom task must never open the factory device workflow.
    assert "fleet" not in tab_keys(m)
    assert client.get("/device-workflow/devices", headers=tokens["customer"]).status_code == 403
    # Deleting the task removes the grant everywhere.
    assert client.delete(f"/admin/tasks/definitions/{key}", headers=tokens["admin"]).status_code == 204
    assert key not in manifest(client, tokens["customer"])["grants"]
    client.delete(f"/admin/workflow-roles/{role['id']}", headers=tokens["admin"])


def test_builtin_tasks_are_protected(client, tokens):
    assert client.delete("/admin/tasks/definitions/device.test", headers=tokens["admin"]).status_code == 409
    off = client.put("/admin/tasks/definitions/device.test", headers=tokens["admin"],
                     json={"label": "Test devices", "is_active": False})
    assert off.status_code == 409
    renamed = client.put("/admin/tasks/definitions/device.test", headers=tokens["admin"],
                         json={"label": "Test units", "description": "x"})
    assert renamed.json()["label"] == "Test units"


# ---- work items ------------------------------------------------------------

def test_work_items_reach_the_assigned_role_only(client, tokens):
    rid = role_id(client, tokens, "Manufacturer")
    item = client.post("/admin/tasks/work", headers=tokens["admin"],
                       json={"title": "Test batch 42", "description": "20 units", "role_id": rid,
                             "task_key": "device.test", "due_at": "2030-01-01T00:00:00Z"})
    assert item.status_code == 201, item.text
    wid = item.json()["id"]
    assert client.post("/admin/tasks/work", headers=tokens["admin"], json={"title": "x"}).status_code == 422
    assert client.post("/admin/tasks/work", headers=tokens["admin"],
                       json={"title": "x", "role_id": rid, "user_id": 1}).status_code == 422
    mine = client.get("/workspace/work", headers=tokens["maker"]).json()
    assert [w["title"] for w in mine] == ["Test batch 42"] and mine[0]["role_name"] == "Manufacturer"
    assert manifest(client, tokens["maker"])["open_work"] == 1
    assert client.get("/workspace/work", headers=tokens["customer"]).json() == []
    assert client.put(f"/workspace/work/{wid}/status", headers=tokens["customer"], json={"status": "done"}).status_code == 403
    done = client.put(f"/workspace/work/{wid}/status", headers=tokens["maker"], json={"status": "done"})
    assert done.status_code == 200 and done.json()["status"] == "done" and done.json()["completed_by_name"]
    assert manifest(client, tokens["maker"])["open_work"] == 0
    assert client.get("/admin/tasks/work", headers=tokens["maker"]).status_code == 403
    assert client.delete(f"/admin/tasks/work/{wid}", headers=tokens["admin"]).status_code == 204


# ---- subscription plans ----------------------------------------------------

def test_admin_can_edit_every_part_of_a_plan(client, tokens):
    plans = client.get("/admin/plans", headers=tokens["admin"]).json()
    plus = next(p for p in plans if p["slug"] == "plus")
    body = {**plus, "name": "Plus+", "tagline": "New tagline", "monthly_minor": 34900, "annual_minor": 335000,
            "cta_label": "Get Plus+", "highlights": ["Five cameras"],
            "features": [{"label": "Cameras", "value": "5"}, {"label": "AI alerts", "value": True}]}
    for read_only in ("id",):
        body.pop(read_only)
    updated = client.put(f"/admin/plans/{plus['id']}", headers=tokens["admin"], json=body)
    assert updated.status_code == 200, updated.text
    public = next(p for p in client.get("/plans").json() if p["id"] == plus["id"])
    assert (public["name"], public["monthly_minor"], public["highlights"]) == ("Plus+", 34900, ["Five cameras"])
    assert public["features"][1] == {"label": "AI alerts", "value": True}


def test_plan_create_hide_popular_delete(client, tokens):
    new = client.post("/admin/plans", headers=tokens["admin"], json={
        "name": "Starter Pack", "monthly_minor": 9900, "annual_minor": 99000, "is_popular": True})
    assert new.status_code == 201 and new.json()["slug"] == "starter-pack"
    pid = new.json()["id"]
    popular = [p for p in client.get("/admin/plans", headers=tokens["admin"]).json() if p["is_popular"]]
    assert [p["id"] for p in popular] == [pid]                      # only one popular plan
    hidden = {**new.json(), "is_active": False}
    hidden.pop("id")
    client.put(f"/admin/plans/{pid}", headers=tokens["admin"], json=hidden)
    assert pid not in [p["id"] for p in client.get("/plans").json()]  # hidden from the public page
    assert client.post("/admin/plans", headers=tokens["admin"], json={"name": "X", "slug": "starter-pack"}).status_code == 409
    assert client.post("/admin/plans", headers=tokens["maker"], json={"name": "Nope"}).status_code == 403
    assert client.post("/admin/plans", headers=tokens["admin"], json={"name": "Bad", "monthly_minor": -5}).status_code == 422
    assert client.delete(f"/admin/plans/{pid}", headers=tokens["admin"]).status_code == 204


def test_admin_edits_and_revokes_customer_subscriptions(client, tokens):
    uid = manifest(client, tokens["customer"])["account"]["id"]
    sub = {"model_name": "Plus+", "period": "monthly", "starts_at": "2030-01-01T00:00:00Z", "ends_at": "2030-02-01T00:00:00Z"}
    created = client.post(f"/admin/manage/users/{uid}/model-subscriptions", headers=tokens["admin"], json=sub)
    sid = created.json()["id"]
    listing = client.get("/admin/subscriptions", headers=tokens["admin"]).json()
    assert any(s["id"] == sid and s["email"] == CUSTOMER and s["status"] == "Scheduled" for s in listing)
    edited = client.put(f"/admin/subscriptions/{sid}", headers=tokens["admin"], json={**sub, "period": "annual", "ends_at": "2031-01-01T00:00:00Z"})
    assert edited.status_code == 200 and edited.json()["period"] == "annual"
    assert client.put(f"/admin/subscriptions/{sid}", headers=tokens["admin"], json={**sub, "ends_at": "2029-01-01T00:00:00Z"}).status_code == 422
    assert client.delete(f"/admin/subscriptions/{sid}", headers=tokens["admin"]).status_code == 204
    assert client.delete(f"/admin/subscriptions/{sid}", headers=tokens["admin"]).status_code == 404


# ---- maintenance mode ------------------------------------------------------

def test_maintenance_locks_everyone_but_admins(client, tokens):
    assert client.get("/webapp/status").json() == {"maintenance": False, "message": ""}
    assert client.put("/admin/maintenance", headers=tokens["maker"], json={"enabled": True}).status_code == 403
    on = client.put("/admin/maintenance", headers=tokens["admin"], json={"enabled": True, "message": "Upgrading servers."})
    assert on.status_code == 200 and on.json()["enabled"] is True

    status = client.get("/webapp/status").json()           # public, always reachable
    assert status == {"maintenance": True, "message": "Upgrading servers."}
    assert client.get("/app/").status_code == 200           # the app shell still loads

    # Signed-in non-admins and anonymous visitors are turned away.
    for who in ("maker", "customer"):
        blocked = client.get("/workspace/manifest", headers=tokens[who])
        assert blocked.status_code == 503 and blocked.json()["maintenance"] is True
    assert client.get("/plans").status_code == 503
    assert client.post("/webapp/signup", json={}).status_code == 503

    # Only an administrator can sign in, and their session keeps working.
    for email in (MAKER, CUSTOMER):
        client.cookies.clear()
        refused = client.post("/auth/login", json={"identifier": email, "password": PASSWORD})
        assert refused.status_code == 403 and "administrators" in refused.json()["detail"]
    client.cookies.clear()
    wrong = client.post("/auth/login", json={"identifier": CUSTOMER, "password": "wrong-password-123"})
    assert wrong.status_code == 401                          # bad credentials still look like bad credentials
    admin = sign_in(client, ADMIN)
    assert client.get("/workspace/manifest", headers=admin).json()["maintenance"]["enabled"] is True
    assert client.get("/plans", headers=admin).status_code == 200

    off = client.put("/admin/maintenance", headers=admin, json={"enabled": False})
    assert off.json()["enabled"] is False
    assert client.get("/webapp/status").json()["maintenance"] is False
    assert client.get("/workspace/manifest", headers=tokens["maker"]).status_code == 200
    sign_in(client, MAKER)                                   # everyone can sign in again


def test_maintenance_survives_a_restart_of_the_cache(client, tokens):
    from backend.services import settings

    client.put("/admin/maintenance", headers=tokens["admin"], json={"enabled": True})
    settings._cache["value"] = None                          # simulate another worker with a cold cache
    assert client.get("/webapp/status").json()["maintenance"] is True
    client.put("/admin/maintenance", headers=tokens["admin"], json={"enabled": False})


# =============================================================================
# Delegation: an admin hands tasks to a role, and the people in it can really do
# those things (and nothing else).
# =============================================================================

@pytest.fixture
def worker(client, tokens):
    """Gives the 'customer' account a fresh role with the requested tasks; cleans up afterwards."""
    made = []

    def give(tasks, name="Test role", mode="replace"):
        role = client.post("/admin/workflow-roles", headers=tokens["admin"],
                           json={"name": name, "description": "", "dashboard_mode": mode}).json()
        assert client.put(f"/admin/workflow-roles/{role['id']}/permissions", headers=tokens["admin"],
                          json={"permissions": tasks}).status_code == 200
        uid = manifest(client, tokens["customer"])["account"]["id"]
        client.put(f"/admin/workflow-roles/{role['id']}/members/{uid}", headers=tokens["admin"])
        made.append(role["id"])
        return tokens["customer"]

    yield give
    for rid in made:
        client.delete(f"/admin/workflow-roles/{rid}", headers=tokens["admin"])


ADMIN_ONLY_PATHS = ["/admin/users/search", "/admin/database", "/admin/logs", "/admin/maintenance",
                    "/admin/tasks/work", "/admin/workflow-roles"]


def test_a_role_with_only_plan_editing_can_edit_plans_and_nothing_else(client, tokens, worker):
    headers = worker(["plans.edit"], "Pricing editor")
    m = manifest(client, headers)
    assert m["mode"] == "staff" and "plans" in tab_keys(m) and "cameras" not in tab_keys(m)
    assert not {"subs", "users", "fleet", "support"} & set(tab_keys(m))
    plans = client.get("/admin/plans", headers=headers)
    assert plans.status_code == 200
    first = plans.json()[0]
    body = {k: v for k, v in first.items() if k != "id"}
    assert client.put(f"/admin/plans/{first['id']}", headers=headers, json={**body, "tagline": "Edited by a delegate"}).status_code == 200
    assert client.get("/admin/subscriptions", headers=headers).status_code == 403
    for path in ADMIN_ONLY_PATHS:
        assert client.get(path, headers=headers).status_code == 403, path
    client.put(f"/admin/plans/{first['id']}", headers=tokens["admin"], json=body)


def test_losing_the_role_removes_the_ability_immediately(client, tokens, worker):
    headers = worker(["plans.edit"], "Temporary")
    assert client.get("/admin/plans", headers=headers).status_code == 200
    rid = role_id(client, tokens, "Temporary")
    uid = manifest(client, headers)["account"]["id"]
    client.delete(f"/admin/workflow-roles/{rid}/members/{uid}", headers=tokens["admin"])
    assert client.get("/admin/plans", headers=headers).status_code == 403
    assert "plans" not in tab_keys(manifest(client, headers))


def test_subscription_managers_can_find_customers_and_assign(client, tokens, worker):
    headers = worker(["subscriptions.manage"], "Billing")
    assert "subs" in tab_keys(manifest(client, headers))
    found = client.get("/admin/subscriptions/customers", params={"q": "demo"}, headers=headers).json()
    assert found and all(set(c) == {"id", "name", "email"} for c in found)
    cid = found[0]["id"]
    sub = {"user_id": cid, "model_name": "Plus", "period": "monthly", "starts_at": "2030-01-01T00:00:00Z", "ends_at": "2030-02-01T00:00:00Z"}
    created = client.post("/admin/subscriptions", headers=headers, json=sub)
    assert created.status_code == 201, created.text
    sid = created.json()["id"]
    assert client.put(f"/admin/subscriptions/{sid}", headers=headers,
                      json={k: v for k, v in sub.items() if k != "user_id"} | {"period": "annual", "ends_at": "2031-01-01T00:00:00Z"}).status_code == 200
    assert client.post("/admin/subscriptions", headers=headers, json={**sub, "user_id": 1}).status_code == 404  # an admin isn't a customer
    assert client.delete(f"/admin/subscriptions/{sid}", headers=headers).status_code == 204
    assert client.get("/admin/plans", headers=headers).status_code == 403  # billing can't edit plans


def test_customer_lookup_is_read_only_and_hides_administrators(client, tokens, worker):
    headers = worker(["users.view"], "Lookup")
    m = manifest(client, headers)
    assert next(t for t in m["tabs"] if t["key"] == "users")["label"] == "Customer lookup"
    result = client.get("/directory/users", params={"q": "demo"}, headers=headers).json()
    assert result["total"] >= 1 and "account_scope" not in result["users"][0] and "organization_id" not in result["users"][0]
    assert client.get("/directory/users", params={"q": "ghosh28"}, headers=headers).json()["total"] == 0   # the admin is hidden
    assert client.get("/admin/users/search", params={"q": "ghosh28"}, headers=tokens["admin"]).json()["total"] == 1
    assert client.post("/admin/manage/users/3/unlock-login", headers=headers).status_code == 403          # can look, not unlock
    assert client.put("/admin/manage/users/3", headers=headers, json={"username": "x"}).status_code == 403


def test_unlock_task_lets_a_worker_clear_a_sign_in_lock(client, tokens, worker):
    headers = worker(["users.view", "security.unlock"], "Security desk")
    assert client.post("/admin/manage/users/3/unlock-login", headers=headers).status_code == 204


def test_complaint_ticket_reviewers_get_a_ticket_tab(client, tokens, worker):
    headers = worker(["support.handle"], "Complaint desk")
    m = manifest(client, headers)
    assert next(t for t in m["tabs"] if t["key"] == "support")["label"] == "Complaint tickets"
    assert client.get("/support/tickets", headers=headers).status_code == 200


def test_tabs_follow_the_tasks_without_code(client, tokens, worker):
    headers = worker(["device.register", "plans.edit", "users.view"], "Mixed", mode="extend")
    m = manifest(client, headers)
    assert m["mode"] == "consumer" and {"cameras", "fleet", "plans", "users"} <= set(tab_keys(m))
    assert [t["key"] for t in m["tasks"]] == ["device.register", "plans.edit", "users.view"]


# ---- user search -----------------------------------------------------------

def test_user_search_matches_name_email_username_and_phone_however_typed(client, tokens):
    admin = tokens["admin"]
    everyone = client.get("/admin/users/search", headers=admin).json()
    assert everyone["total"] == len(everyone["users"]) >= 4
    target = next(u for u in everyone["users"] if u["email"] == CUSTOMER)
    digits = "".join(c for c in target["mobile"] if c.isdigit())
    tries = [target["email"], target["email"].split("@")[0], target["username"], target["first_name"],
             f"{target['first_name']} {target['last_name']}".strip(), target["mobile"], digits,
             digits[-6:], f"+{digits[:2]} {digits[2:7]}-{digits[7:]}", str(target["id"])]
    for q in tries:
        ids = [u["id"] for u in client.get("/admin/users/search", params={"q": q}, headers=admin).json()["users"]]
        assert target["id"] in ids, f"search for {q!r} should find the user"
    assert client.get("/admin/users/search", params={"q": "zzz-nobody"}, headers=admin).json()["total"] == 0
    # wildcards are matched literally, never as patterns
    assert client.get("/admin/users/search", params={"q": "%"}, headers=admin).json()["total"] == 0


def test_user_search_paging_and_filters(client, tokens):
    admin = tokens["admin"]
    first = client.get("/admin/users/search", params={"limit": 2}, headers=admin).json()
    second = client.get("/admin/users/search", params={"limit": 2, "offset": 2}, headers=admin).json()
    assert len(first["users"]) == 2 and first["total"] == second["total"]
    assert not {u["id"] for u in first["users"]} & {u["id"] for u in second["users"]}
    only = client.get("/admin/users/search", params={"role": "superadmin"}, headers=admin).json()
    assert [u["role"] for u in only["users"]] == ["superadmin"]
    assert client.get("/admin/users/search", params={"status": "disabled"}, headers=admin).json()["users"] == []
    assert client.get("/admin/users/search", params={"limit": 500}, headers=admin).status_code == 422
    assert client.get("/admin/users/search", headers=tokens["maker"]).status_code == 403
    assert "workflow_roles" in first["users"][0] and "name" in first["users"][0]


# ---- database browser ------------------------------------------------------

def test_database_browser_lists_tables_and_describes_them(client, tokens):
    admin = tokens["admin"]
    overview = client.get("/admin/database", headers=admin).json()
    names = {t["name"] for t in overview["tables"]}
    assert {"users", "subscription_plans", "workflow_roles"} <= names and overview["total_rows"] > 0
    assert overview["file"].endswith(".sqlite3") and "/" not in overview["file"]          # no server paths leaked
    users = client.get("/admin/database/tables/users", headers=admin).json()
    assert {"id", "email", "password_hash"} <= {c["name"] for c in users["columns"]}
    assert next(c for c in users["columns"] if c["name"] == "password_hash")["secret"] is True
    assert any(r["table"] == "workflow_role_members" for r in users["referenced_by"])
    members = client.get("/admin/database/tables/workflow_role_members", headers=admin).json()
    assert any(f["table"] == "users" for f in members["foreign_keys"])


def test_database_browser_never_reveals_secrets(client, tokens):
    admin = tokens["admin"]
    page = client.get("/admin/database/tables/users/rows", headers=admin).json()
    assert page["columns"] == [c for c in page["columns"]]
    hash_at = page["columns"].index("password_hash")
    assert all(row[hash_at] == {"hidden": True} for row in page["rows"])
    assert "argon" not in str(page).lower() and "$" not in str([r[hash_at] for r in page["rows"]])
    sessions = client.get("/admin/database/tables/sessions/rows", headers=admin).json()
    assert all(row[sessions["columns"].index("token_hash")] == {"hidden": True} for row in sessions["rows"])
    csv_text = client.get("/admin/database/tables/users/export", headers=admin).text
    assert "[hidden]" in csv_text and "password_hash" in csv_text.splitlines()[0]
    assert client.get("/admin/database/tables/users/rows", params={"sort": "password_hash"}, headers=admin).status_code == 422
    assert client.get("/admin/database/tables/users/rows", params={"filter_col": "password_hash", "filter_val": "x"}, headers=admin).status_code == 422


def test_database_browser_search_sort_filter_and_injection_safety(client, tokens):
    admin = tokens["admin"]
    rows = lambda **p: client.get("/admin/database/tables/users/rows", params=p, headers=admin)
    found = rows(q=CUSTOMER).json()
    assert found["total"] == 1 and CUSTOMER in str(found["rows"])
    by_id = rows(sort="id", direction="desc").json()
    ids = [r[by_id["columns"].index("id")] for r in by_id["rows"]]
    assert ids == sorted(ids, reverse=True)
    exact = rows(filter_col="id", filter_val="2").json()
    assert exact["total"] == 1
    assert rows(limit=1).json()["rows"].__len__() == 1 and rows(limit=999).status_code == 422
    for evil in ('users"; DROP TABLE users; --', "sqlite_master", "users WHERE 1=1", "../x"):
        assert client.get("/admin/database/tables/" + evil.replace("/", "%2F"), headers=admin).status_code in (404, 422), evil
    assert rows(sort='id; DROP TABLE users').status_code == 422
    assert rows(q="'; DROP TABLE users; --").json()["total"] == 0
    assert client.get("/admin/database/tables/users", headers=admin).status_code == 200      # still there


def test_database_connection_is_read_only(client, tokens):
    from backend.api.database_browser import reader

    with reader() as db:
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM users")
        with pytest.raises(sqlite3.OperationalError):
            db.execute("CREATE TABLE evil (x)")


def test_only_superadmins_can_open_the_database_or_logs(client, tokens, worker):
    headers = worker(["plans.edit", "subscriptions.manage", "users.view", "support.handle"], "Everything delegable")
    for path in ("/admin/database", "/admin/database/tables/users", "/admin/database/tables/users/rows",
                 "/admin/database/tables/users/export", "/admin/logs"):
        assert client.get(path, headers=headers).status_code == 403, path
        assert client.get(path).status_code == 401, path


# ---- server terminal -------------------------------------------------------

def test_server_terminal_streams_new_lines_and_redacts_secrets(client, tokens):
    import logging
    from backend.services import logbuffer

    admin = tokens["admin"]
    start = client.get("/admin/logs", headers=admin).json()["last_seq"]
    log = logging.getLogger("backend.test")
    log.info("Plan saved by admin")
    log.warning("Sign-in callback https://x/cb?code=SECRET123&state=ABC999&ok=1")
    log.error("Something broke")
    logbuffer.add("INFO", "uvicorn.access", '127.0.0.1:1 - "GET /workspace/manifest HTTP/1.1" 200')   # background noise
    logbuffer.add("INFO", "uvicorn.access", '127.0.0.1:1 - "GET /plans HTTP/1.1" 503')
    new = client.get("/admin/logs", params={"after": start}, headers=admin).json()
    text = " ".join(e["message"] for e in new["entries"])
    assert "Plan saved by admin" in text and "Something broke" in text
    assert "SECRET123" not in text and "ABC999" not in text and "code=[redacted]" in text and "ok=1" in text
    assert "/workspace/manifest" not in text                                   # noise isn't stored
    assert [e["seq"] for e in new["entries"]] == sorted(e["seq"] for e in new["entries"])
    assert next(e for e in new["entries"] if "/plans" in e["message"])["level"] == "ERROR"   # 5xx coloured as an error
    assert client.get("/admin/logs", params={"after": new["last_seq"]}, headers=admin).json()["entries"] == []
    errors = client.get("/admin/logs", params={"after": start, "level": "error"}, headers=admin).json()["entries"]
    assert {e["level"] for e in errors} == {"ERROR"}
    searched = client.get("/admin/logs", params={"after": start, "q": "plan saved"}, headers=admin).json()["entries"]
    assert len(searched) == 1
    assert client.get("/admin/logs", headers=tokens["maker"]).status_code == 403


def test_the_log_buffer_has_a_limit(client, tokens):
    from backend.services import logbuffer

    for i in range(logbuffer.CAPACITY + 50):
        logbuffer.add("INFO", "test", f"line {i}")
    assert len(logbuffer.read(limit=2000)["entries"]) <= 2000
    assert len(logbuffer._entries) == logbuffer.CAPACITY


def test_terminal_can_hide_the_web_apps_own_file_requests(client, tokens):
    from backend.services import logbuffer

    admin = tokens["admin"]
    start = client.get("/admin/logs", headers=admin).json()["last_seq"]
    logbuffer.add("INFO", "uvicorn.access", '127.0.0.1:1 - "GET /app/js/main.js HTTP/1.1" 200')
    logbuffer.add("INFO", "uvicorn.access", '127.0.0.1:1 - "POST /auth/login HTTP/1.1" 200')
    everything = client.get("/admin/logs", params={"after": start}, headers=admin).json()["entries"]
    hidden = client.get("/admin/logs", params={"after": start, "hide_static": "true"}, headers=admin).json()["entries"]
    assert len(everything) == 2 and [e["message"] for e in hidden] == ['127.0.0.1:1 - "POST /auth/login HTTP/1.1" 200']
