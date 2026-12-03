import re
import sqlite3
from contextlib import closing
from typing import Annotated

import phonenumbers
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.database.init_db import DB_PATH
from backend.schemas.auth import LoginRequest, LoginResponse
from backend.services.settings import maintenance_state
from backend.services.auth import (
    SESSION_LIFETIME,
    get_session_user,
    login,
    revoke_session,
)


router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer),
]


def require_token(credentials: BearerCredentials) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


Token = Annotated[str, Depends(require_token)]


def active_session_user(token: str) -> dict | None:
    user = get_session_user(token)
    if user is None:
        return None

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)) as db:
        disabled_table = db.execute(
            """
            SELECT 1 FROM sqlite_schema
            WHERE type = 'table' AND name = 'disabled_accounts'
            """
        ).fetchone()

        if disabled_table is not None:
            disabled = db.execute(
                "SELECT 1 FROM disabled_accounts WHERE user_id = ?",
                (user["id"],),
            ).fetchone()
            if disabled is not None:
                return None

    return user


def current_user(token: Token) -> dict:
    user = active_session_user(token)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def resolve_login_identifier(identifier: str) -> str:
    identifier = identifier.strip()

    # Email and full international numbers use the existing login service.
    if not re.fullmatch(r"[0-9 ()-]+", identifier):
        return identifier

    local_digits = re.sub(r"[^0-9]", "", identifier)
    if not local_digits:
        raise HTTPException(status_code=401, detail="Invalid credentials.")

    matches: set[str] = set()

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)) as db:
        for (mobile,) in db.execute("SELECT mobile FROM users WHERE mobile LIKE '+%'"):
            try:
                number = phonenumbers.parse(mobile, None)
            except phonenumbers.NumberParseException:
                continue

            national_number = phonenumbers.national_significant_number(number)
            national_format = phonenumbers.format_number(
                number, phonenumbers.PhoneNumberFormat.NATIONAL
            )
            national_digits = re.sub(r"[^0-9]", "", national_format)

            if local_digits in (national_number, national_digits):
                matches.add(mobile)
                if len(matches) > 1:
                    break

    if len(matches) != 1:
        raise HTTPException(
            status_code=401,
            detail="Could not sign in with that number. Try your email or full phone number.",
        )

    return next(iter(matches))


@router.post("/login", response_model=LoginResponse)
def login_route(body: LoginRequest, response: Response, request: Request) -> LoginResponse:
    from backend.api import login_security

    keys = login_security.client_keys(request, response)
    try:
        login_security.reserve(keys)
        identifier = resolve_login_identifier(body.identifier)
        user_id = login_security.account_for(identifier)
        login_security.check_account(user_id)
        token = login(identifier, body.password.get_secret_value())
        user = active_session_user(token) if token is not None else None
        if user is None:
            if token is not None:
                revoke_session(token)
            login_security.settle(keys, user_id, success=False)
            raise HTTPException(status_code=401, detail="Invalid credentials.")
        try:
            login_security.settle(keys, user["id"], success=True)
        except HTTPException:
            revoke_session(token)
            raise
        # During maintenance only administrators may sign in.
        if user["role"] != "superadmin" and maintenance_state(fresh=True)["enabled"]:
            revoke_session(token)
            raise HTTPException(
                status_code=403,
                detail="Zyravex is in maintenance. Only administrators can sign in right now.",
            )
    except HTTPException as exc:
        exc.headers = {**(exc.headers or {}), "Set-Cookie": response.headers["set-cookie"]}
        raise

    response.headers["Cache-Control"] = "no-store"
    return LoginResponse(access_token=token, expires_in=SESSION_LIFETIME)


@router.get("/me")
def me(
    response: Response,
    user: Annotated[dict, Depends(current_user)],
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/logout", status_code=204)
def logout(token: Token) -> Response:
    revoke_session(token)
    return Response(status_code=204)