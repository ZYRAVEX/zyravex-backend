import re
import sqlite3
from contextlib import closing
from hashlib import sha256
from os import getenv
from secrets import token_urlsafe
from time import time
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Response,
)
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from backend.api.roles import require_superadmin
from backend.database.init_db import DB_PATH
from backend.services.create_superadmin import hash_password, normalize_mobile

router = APIRouter(tags=["Account onboarding"])

PENDING_PASSWORD = "pending_setup"
SETUP_LINK_LIFETIME = 30 * 60
LOCAL_BASE_URL = "http://127.0.0.1:8000"

PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class AccountDetails(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)
    mobile: str = Field(min_length=1, max_length=32)


class AdminCreate(AccountDetails):
    organization_id: int = Field(gt=0)


class ConsumerCreate(AccountDetails):
    username: str = Field(
        min_length=3,
        max_length=40,
        pattern=r"^[a-zA-Z0-9_]+$",
    )


def connect_db() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def clean_mobile(value: str) -> str:
    value = value.strip()
    if re.fullmatch(r"[0-9]{10}", value):
        value = f"+91{value}"

    try:
        return normalize_mobile(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def clean_email(value: str) -> str:
    email = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    return email


@router.post(
    "/organizations",
    status_code=201,
    dependencies=[Depends(require_superadmin)],
)
def create_organization(body: OrganizationCreate) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Enter an organization name.")

    try:
        with closing(connect_db()) as db, db:
            organization_id = db.execute(
                "INSERT INTO organizations (name) VALUES (?)",
                (name,),
            ).lastrowid
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise HTTPException(
                status_code=409, detail="Organization name already exists."
            ) from exc
        raise

    return {"id": organization_id, "name": name}


@router.post(
    "/organization-admins",
    status_code=201,
    dependencies=[Depends(require_superadmin)],
)
def create_organization_admin(body: AdminCreate) -> dict:
    email = clean_email(body.email)
    mobile = clean_mobile(body.mobile)

    try:
        with closing(connect_db()) as db, db:
            db.execute("BEGIN IMMEDIATE")

            organization = db.execute(
                "SELECT id FROM organizations WHERE id = ?",
                (body.organization_id,),
            ).fetchone()
            if organization is None:
                raise HTTPException(status_code=404, detail="Organization not found.")

            user_id = db.execute(
                """
                INSERT INTO users (
                    first_name, last_name, email, mobile, password_hash,
                    role, account_scope, organization_id
                )
                VALUES (?, ?, ?, ?, ?, 'admin', 'organization', ?)
                """,
                (
                    body.first_name,
                    body.last_name,
                    email,
                    mobile,
                    PENDING_PASSWORD,
                    body.organization_id,
                ),
            ).lastrowid
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise HTTPException(
                status_code=409, detail="Email or mobile number already exists."
            ) from exc
        raise

    return {
        "id": user_id,
        "first_name": body.first_name,
        "last_name": body.last_name,
        "email": email,
        "mobile": mobile,
        "role": "admin",
        "organization_id": body.organization_id,
        "password_setup_pending": True,
    }


@router.post("/consumers/register", status_code=201)
def register_consumer(body: ConsumerCreate) -> dict:
    email = clean_email(body.email)
    mobile = clean_mobile(body.mobile)
    username = body.username.lower()

    try:
        with closing(connect_db()) as db, db:
            user_id = db.execute(
                """
                INSERT INTO users (
                    first_name, last_name, username, email, mobile,
                    password_hash, role, account_scope, organization_id
                )
                VALUES (?, ?, ?, ?, ?, ?, 'consumer', 'personal', NULL)
                """,
                (
                    body.first_name,
                    body.last_name,
                    username,
                    email,
                    mobile,
                    PENDING_PASSWORD,
                ),
            ).lastrowid
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise HTTPException(
                status_code=409,
                detail="That username, email, or mobile number is already in use.",
            ) from exc
        raise

    return {
        "id": user_id,
        "username": username,
        "role": "consumer",
        "organization_id": None,
        "password_setup_pending": True,
    }


def print_local_setup_link(url: str) -> None:
    print(f"Local password setup link: {url}", flush=True)


@router.post("/password-setup/request/{mobile}", status_code=202)
def request_setup_link(
    mobile: str,
    response: Response,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    if getenv("ZYRAVEX_LOCAL_SETUP_LINKS") != "1":
        raise HTTPException(
            status_code=503,
            detail="Password setup delivery is unavailable.",
        )

    mobile = clean_mobile(mobile)
    code = token_urlsafe(32)
    token_hash = sha256(code.encode("ascii")).hexdigest()

    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")

        user = db.execute(
            """
            SELECT id, mobile
            FROM users
            WHERE mobile = ? AND password_hash = ?
            """,
            (mobile, PENDING_PASSWORD),
        ).fetchone()

        if user is not None:
            db.execute(
                """
                INSERT INTO password_setup_tokens (user_id, token_hash, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    token_hash = excluded.token_hash,
                    expires_at = excluded.expires_at
                """,
                (user[0], token_hash, int(time()) + SETUP_LINK_LIFETIME),
            )

    if user is not None:
        user_id, registered_mobile = user
        phone_in_url = registered_mobile
        if re.fullmatch(r"\+91[0-9]{10}", registered_mobile):
            phone_in_url = registered_mobile[3:]

        setup_url = (
            f"{LOCAL_BASE_URL}/password-setup/id={user_id}/{phone_in_url}"
            f"?code={code}"
        )
        background_tasks.add_task(print_local_setup_link, setup_url)

    response.headers["Cache-Control"] = "no-store"
    return {
        "message": "If an account is awaiting password setup, a link will be sent."
    }


def valid_setup_link(
    db: sqlite3.Connection,
    user_id: int,
    mobile: str,
    code: str,
) -> bool:
    if not 1 <= user_id <= 2**63 - 1:
        return False
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
        return False

    if re.fullmatch(r"[0-9]{10}", mobile):
        mobile = f"+91{mobile}"

    token_hash = sha256(code.encode("ascii")).hexdigest()

    row = db.execute(
        """
        SELECT 1
        FROM password_setup_tokens AS t
        JOIN users AS u ON u.id = t.user_id
        WHERE t.token_hash = ?
          AND t.expires_at > ?
          AND u.password_hash = ?
          AND u.id = ?
          AND u.mobile = ?
        """,
        (token_hash, int(time()), PENDING_PASSWORD, user_id, mobile),
    ).fetchone()

    return row is not None


def setup_page(code: str, error: str = "", status_code: int = 200) -> HTMLResponse:
    # The route validates the code before rendering it.
    message = f'<p role="alert">{error}</p>' if error else ""

    return HTMLResponse(
        f"""
        <!doctype html>
        <html lang="en">
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>Set your Zyravex password</title>
        </head>
        <body>
            <h1>Set your Zyravex password</h1>
            {message}
            <form method="post" action="?code={code}">
                <p>
                    <label for="password">New password</label>
                    <input id="password" name="password" type="password"
                           autocomplete="new-password" maxlength="128" required>
                </p>
                <p>
                    <label for="confirm_password">Confirm password</label>
                    <input id="confirm_password" name="confirm_password"
                           type="password" autocomplete="new-password"
                           maxlength="128" required>
                </p>
                <button type="submit">Set password</button>
            </form>
        </body>
        </html>
        """,
        status_code=status_code,
        headers=PAGE_HEADERS,
    )


def invalid_link() -> HTMLResponse:
    return HTMLResponse(
        "<h1>This setup link is invalid, expired, or already used.</h1>",
        status_code=404,
        headers=PAGE_HEADERS,
    )


@router.get("/password-setup/id={user_id}/{mobile}", response_class=HTMLResponse)
def show_password_form(
    user_id: int,
    mobile: str,
    code: str = "",
) -> HTMLResponse:
    with closing(connect_db()) as db:
        if not valid_setup_link(db, user_id, mobile, code):
            return invalid_link()

    return setup_page(code)


@router.post("/password-setup/id={user_id}/{mobile}", response_class=HTMLResponse)
def set_password(
    user_id: int,
    mobile: str,
    password: Annotated[SecretStr, Form()],
    confirm_password: Annotated[SecretStr, Form()],
    code: str = "",
) -> HTMLResponse:
    new_password = password.get_secret_value()

    with closing(connect_db()) as db:
        if not valid_setup_link(db, user_id, mobile, code):
            return invalid_link()

        if not new_password.strip() or len(new_password) > 128:
            return setup_page(code, "Enter a password up to 128 characters.", 400)

        if new_password != confirm_password.get_secret_value():
            return setup_page(code, "Passwords do not match.", 400)

        password_hash = hash_password(new_password)

        with db:
            db.execute("BEGIN IMMEDIATE")

            # Check again under the write lock before consuming the code.
            if not valid_setup_link(db, user_id, mobile, code):
                return invalid_link()

            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )
            db.execute(
                "DELETE FROM password_setup_tokens WHERE user_id = ?",
                (user_id,),
            )

    return HTMLResponse(
        "<h1>Password set</h1>"
        "<p>You can now sign in with your email or mobile number.</p>",
        headers=PAGE_HEADERS,
    )