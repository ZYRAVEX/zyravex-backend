"""Subscription plans (public list + admin editor) and admin control of the
subscriptions that have been assigned to customers."""

import json
import re
import sqlite3
import time
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import Field, StrictBool

from backend.api.consumer_dashboard import Subscription
from backend.api.access import requires
from backend.api.device_workflow import Input, RecordId, connection

router = APIRouter(tags=["Subscription plans"])
MAX_MINOR = 10**10


class Feature(Input):
    label: str = Field(min_length=1, max_length=80)
    value: StrictBool | Annotated[str, Field(max_length=60)]


class PlanBody(Input):
    name: str = Field(min_length=1, max_length=60)
    slug: str | None = Field(default=None, min_length=1, max_length=40, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    tagline: str = Field(default="", max_length=200)
    monthly_minor: int | None = Field(default=None, ge=0, le=MAX_MINOR)
    annual_minor: int | None = Field(default=None, ge=0, le=MAX_MINOR)
    cta_label: str = Field(default="Choose plan", min_length=1, max_length=40)
    is_popular: StrictBool = False
    is_active: StrictBool = True
    sort_order: int = Field(default=100, ge=-1000, le=100000)
    highlights: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(default_factory=list, max_length=12)
    features: list[Feature] = Field(default_factory=list, max_length=40)


def plan_record(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"], "slug": row["slug"], "name": row["name"], "tagline": row["tagline"],
        "monthly_minor": row["monthly_minor"], "annual_minor": row["annual_minor"],
        "cta_label": row["cta_label"], "is_popular": bool(row["is_popular"]),
        "is_active": bool(row["is_active"]), "sort_order": row["sort_order"],
        "highlights": json.loads(row["highlights"]), "features": json.loads(row["features"]),
    }


def unique_slug(db, base: str, ignore_id: int | None = None) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:32] or "plan"
    slug, n = base, 1
    while db.execute("SELECT 1 FROM subscription_plans WHERE slug = ? AND id IS NOT ?", (slug, ignore_id)).fetchone():
        n += 1
        slug = f"{base}-{n}"
    return slug


def one_popular(db, plan_id: int) -> None:
    db.execute("UPDATE subscription_plans SET is_popular = 0 WHERE id != ?", (plan_id,))


def get_plan(db, plan_id: int) -> sqlite3.Row:
    row = db.execute("SELECT * FROM subscription_plans WHERE id = ?", (plan_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Plan not found.")
    return row


@router.get("/plans")
def public_plans(response: Response) -> list[dict]:
    """Public: the active plans shown on the Subscription page."""
    response.headers["Cache-Control"] = "no-store"
    with connection() as db:
        return [plan_record(r) for r in db.execute(
            "SELECT * FROM subscription_plans WHERE is_active = 1 ORDER BY sort_order, id")]


@router.get("/admin/plans", dependencies=[requires("plans.edit")])
def admin_plans() -> list[dict]:
    with connection() as db:
        return [plan_record(r) for r in db.execute("SELECT * FROM subscription_plans ORDER BY sort_order, id")]


def values(body: PlanBody) -> tuple:
    return (
        body.name, body.tagline, body.monthly_minor, body.annual_minor, body.cta_label,
        int(body.is_popular), int(body.is_active), body.sort_order,
        json.dumps(body.highlights), json.dumps([f.model_dump() for f in body.features]),
    )


@router.post("/admin/plans", status_code=201, dependencies=[requires("plans.edit")])
def create_plan(body: PlanBody) -> dict:
    now = int(time.time())
    with connection(write=True) as db:
        slug = unique_slug(db, body.slug or body.name)
        if body.slug and slug != body.slug.lower():
            raise HTTPException(409, "A plan with that identifier already exists.")
        created = db.execute(
            """
            INSERT INTO subscription_plans(slug, name, tagline, monthly_minor, annual_minor, cta_label,
                is_popular, is_active, sort_order, highlights, features, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (slug, *values(body), now, now),
        )
        if body.is_popular:
            one_popular(db, created.lastrowid)
        return plan_record(get_plan(db, created.lastrowid))


@router.put("/admin/plans/{plan_id}", dependencies=[requires("plans.edit")])
def update_plan(plan_id: RecordId, body: PlanBody) -> dict:
    with connection(write=True) as db:
        current = get_plan(db, plan_id)
        slug = current["slug"]
        if body.slug and body.slug.lower() != slug.lower():
            slug = unique_slug(db, body.slug, plan_id)
            if slug != body.slug.lower():
                raise HTTPException(409, "A plan with that identifier already exists.")
        db.execute(
            """
            UPDATE subscription_plans SET slug = ?, name = ?, tagline = ?, monthly_minor = ?, annual_minor = ?,
                cta_label = ?, is_popular = ?, is_active = ?, sort_order = ?, highlights = ?, features = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (slug, *values(body), int(time.time()), plan_id),
        )
        if body.is_popular:
            one_popular(db, plan_id)
        return plan_record(get_plan(db, plan_id))


@router.delete("/admin/plans/{plan_id}", status_code=204, dependencies=[requires("plans.edit")])
def delete_plan(plan_id: RecordId) -> Response:
    with connection(write=True) as db:
        get_plan(db, plan_id)
        db.execute("DELETE FROM subscription_plans WHERE id = ?", (plan_id,))
    return Response(status_code=204)


# ---- subscriptions that admins have assigned to customers -------------------

@router.get("/admin/subscriptions", dependencies=[requires("subscriptions.manage")])
def customer_subscriptions() -> list[dict]:
    now = int(time.time())
    with connection() as db:
        return [dict(r) for r in db.execute(
            """
            SELECT s.id, s.user_id, s.model_name, s.period, s.starts_at, s.ends_at,
                   u.email, u.username,
                   CASE WHEN s.starts_at > ? THEN 'Scheduled'
                        WHEN s.ends_at > ? THEN 'Active' ELSE 'Expired' END AS status
            FROM consumer_model_subscriptions AS s JOIN users AS u ON u.id = s.user_id
            ORDER BY s.ends_at DESC, s.id DESC
            """, (now, now))]


class AssignBody(Subscription):
    user_id: int = Field(ge=1, le=2**63 - 1)


@router.get("/admin/subscriptions/customers", dependencies=[requires("subscriptions.manage")])
def find_customers(q: Annotated[str, Query(max_length=100)] = "") -> list[dict]:
    """Customer picker for the assign form: up to 10 matches by name, email or phone."""
    from backend.api.directory import search_users

    with connection() as db:
        found = search_users(db, q, role="consumer", status="active", limit=10, offset=0)["users"]
    return [{"id": u["id"], "name": u["name"], "email": u["email"]} for u in found]


@router.post("/admin/subscriptions", status_code=201, dependencies=[requires("subscriptions.manage")])
def assign_subscription(body: AssignBody) -> dict:
    start, end = int(body.starts_at.timestamp()), int(body.ends_at.timestamp())
    if end <= start:
        raise HTTPException(422, "The end date must be after the start date.")
    with connection(write=True) as db:
        if db.execute("SELECT 1 FROM users WHERE id = ? AND role = 'consumer'", (body.user_id,)).fetchone() is None:
            raise HTTPException(404, "Customer not found.")
        created = db.execute(
            "INSERT INTO consumer_model_subscriptions(user_id, model_name, period, starts_at, ends_at) VALUES (?, ?, ?, ?, ?)",
            (body.user_id, body.model_name, body.period, start, end))
        return {"id": created.lastrowid}


@router.put("/admin/subscriptions/{subscription_id}", dependencies=[requires("subscriptions.manage")])
def edit_customer_subscription(subscription_id: RecordId, body: Subscription) -> dict:
    start, end = int(body.starts_at.timestamp()), int(body.ends_at.timestamp())
    if end <= start:
        raise HTTPException(422, "The end date must be after the start date.")
    with connection(write=True) as db:
        changed = db.execute(
            "UPDATE consumer_model_subscriptions SET model_name=?, period=?, starts_at=?, ends_at=? WHERE id=?",
            (body.model_name, body.period, start, end, subscription_id),
        )
        if changed.rowcount == 0:
            raise HTTPException(404, "Subscription not found.")
        return {"id": subscription_id, "model_name": body.model_name, "period": body.period,
                "starts_at": start, "ends_at": end}


@router.delete("/admin/subscriptions/{subscription_id}", status_code=204, dependencies=[requires("subscriptions.manage")])
def revoke_customer_subscription(subscription_id: RecordId) -> Response:
    with connection(write=True) as db:
        removed = db.execute("DELETE FROM consumer_model_subscriptions WHERE id = ?", (subscription_id,))
        if removed.rowcount == 0:
            raise HTTPException(404, "Subscription not found.")
    return Response(status_code=204)
