import re
import sqlite3
from contextlib import closing
from hashlib import sha256
from html import escape
from os import getenv
from secrets import token_urlsafe
from time import time
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException
from fastapi.responses import HTMLResponse

from backend.api.onboarding import (
    LOCAL_BASE_URL,
    PAGE_HEADERS,
    PENDING_PASSWORD,
    clean_mobile,
    connect_db,
    hash_password,
)

router = APIRouter(tags=["Password reset"])
RESET_LINK_LIFETIME = 30 * 60


def page(title: str, content: str, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(
        f"""<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{escape(title)}</title>
</head>
<body>
    <h1>{escape(title)}</h1>
    {content}
</body>
</html>""",
        status_code=status_code,
        headers=PAGE_HEADERS,
    )


def login_identifier(value: str) -> tuple[str | None, str | None]:
    value = value.strip()
    if "@" in value:
        return value.lower(), None

    try:
        return None, clean_mobile(value)
    except HTTPException:
        return None, None


@router.get("/reset-password", response_class=HTMLResponse)
def show_reset_request() -> HTMLResponse:
    return page(
        "Reset your Zyravex password",
        """
        <form method="post" action="/reset-password">
            <label for="identifier">Email or mobile number</label>
            <input id="identifier" name="identifier" type="text"
                   autocomplete="username" maxlength="254" required>
            <button type="submit">Request reset link</button>
        </form>
        """,
    )


@router.post("/reset-password", response_class=HTMLResponse, status_code=202)
def request_reset(
    identifier: Annotated[str, Form(max_length=254)],
    background_tasks: BackgroundTasks,
) -> HTMLResponse:
    if getenv("ZYRAVEX_LOCAL_SETUP_LINKS") != "1":
        return page(
            "Password reset is unavailable",
            "<p>Please try again later.</p>",
            503,
        )

    email, mobile = login_identifier(identifier)
    code = token_urlsafe(32)
    token_hash = sha256(code.encode("ascii")).hexdigest()

    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        user = db.execute(
            """
            SELECT id
            FROM users
            WHERE (email = ? OR mobile = ?) AND password_hash <> ?
            """,
            (email, mobile, PENDING_PASSWORD),
        ).fetchone()

        if user is not None:
            db.execute(
                """
                INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    token_hash = excluded.token_hash,
                    expires_at = excluded.expires_at
                """,
                (user[0], token_hash, int(time()) + RESET_LINK_LIFETIME),
            )

    if user is not None:
        url = f"{LOCAL_BASE_URL}/reset-password/{code}"
        background_tasks.add_task(
            print, f"Local password reset link: {url}", flush=True
        )

    return page(
        "Reset request received",
        "<p>If an account matches those details, a reset link will be sent.</p>",
        202,
    )


def find_reset_user(db: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
        return None

    return db.execute(
        """
        SELECT u.id, u.email, u.mobile, u.password_hash
        FROM password_reset_tokens AS t
        JOIN users AS u ON u.id = t.user_id
        WHERE t.token_hash = ?
          AND t.expires_at > ?
          AND u.password_hash <> ?
        """,
        (
            sha256(code.encode("ascii")).hexdigest(),
            int(time()),
            PENDING_PASSWORD,
        ),
    ).fetchone()


def invalid_reset_link() -> HTMLResponse:
    return page(
        "Reset link unavailable",
        '<p>This link is invalid, expired, or already used.</p>'
        '<p><a href="/reset-password">Request a new link</a></p>',
        404,
    )


def reset_form(
    code: str,
    error: str = "",
    status_code: int = 200,
) -> HTMLResponse:
    message = f'<p role="alert">{escape(error)}</p>' if error else ""

    return page(
        "Choose a new password",
        f"""
        {message}
        <form method="post" action="/reset-password/{escape(code)}">
            <p>
                <label for="identifier">Email or mobile number</label>
                <input id="identifier" name="identifier" type="text"
                       autocomplete="username" maxlength="254" required>
            </p>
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
            <button type="submit">Reset password</button>
        </form>
        """,
        status_code,
    )


@router.get("/reset-password/{code}", response_class=HTMLResponse)
def show_reset_form(code: str) -> HTMLResponse:
    with closing(connect_db()) as db:
        db.row_factory = sqlite3.Row
        if find_reset_user(db, code) is None:
            return invalid_reset_link()

    return reset_form(code)


@router.post("/reset-password/{code}", response_class=HTMLResponse)
def reset_password(
    code: str,
    identifier: Annotated[str, Form(max_length=254)],
    password: Annotated[str, Form(max_length=128)],
    confirm_password: Annotated[str, Form(max_length=128)],
) -> HTMLResponse:
    email, mobile = login_identifier(identifier)

    with closing(connect_db()) as db:
        db.row_factory = sqlite3.Row
        user = find_reset_user(db, code)
        if user is None:
            return invalid_reset_link()

        email_matches = email is not None and email == user["email"].lower()
        mobile_matches = mobile is not None and mobile == user["mobile"]
        if not (email_matches or mobile_matches):
            return reset_form(code, "Recheck your email or mobile number.", 400)

        if not password.strip():
            return reset_form(code, "Enter a new password.", 400)
        if password != confirm_password:
            return reset_form(code, "Passwords do not match.", 400)

        new_hash = hash_password(password)

        with db:
            db.execute("BEGIN IMMEDIATE")
            current = find_reset_user(db, code)

            if current is None or tuple(current) != tuple(user):
                return invalid_reset_link()

            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (new_hash, user["id"]),
            )
            db.execute(
                "DELETE FROM password_reset_tokens WHERE user_id = ?",
                (user["id"],),
            )
            db.execute(
                "DELETE FROM sessions WHERE user_id = ?",
                (user["id"],),
            )

    return page(
        "Password reset",
        "<p>You can now sign in with your new password.</p>",
    )