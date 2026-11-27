"""Opt-in OpenID Connect for the Zyravex consumer dashboard.

The existing authentication service must expose issue_social_session(user_id).
"""

import base64
import hashlib
import os
import secrets
import sqlite3
import time
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from backend.api.device_workflow import connection
from backend.services import auth

router = APIRouter(prefix="/webapp/social", tags=["Social sign-in"])
MICROSOFT = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
PROVIDERS = {
    "google": ("https://accounts.google.com/o/oauth2/v2/auth",
               "https://oauth2.googleapis.com/token", "https://www.googleapis.com/oauth2/v3/certs",
               "https://accounts.google.com", "openid email"),
    "apple": ("https://appleid.apple.com/auth/authorize",
              "https://appleid.apple.com/auth/token", "https://appleid.apple.com/auth/keys",
              "https://appleid.apple.com", "openid email"),
    "microsoft": (MICROSOFT + "/authorize", MICROSOFT + "/token",
                  "https://login.microsoftonline.com/consumers/discovery/v2.0/keys",
                  "https://login.microsoftonline.com/9188040d-6c67-4c5b-b112-36a304b66dad/v2.0",
                  "openid email"),
}
BINDING = "zyravex_oidc_binding"
TICKET = "zyravex_oidc_ticket"
TTL = 600


def migrate():
    with connection(write=True) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS consumer_social_identities(
                provider TEXT NOT NULL, subject TEXT NOT NULL,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                PRIMARY KEY(provider, subject)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS webapp_social_attempts(
                state TEXT PRIMARY KEY, provider TEXT NOT NULL,
                binding TEXT NOT NULL, nonce TEXT NOT NULL, verifier TEXT NOT NULL,
                expires INTEGER NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS webapp_social_tickets(
                ticket TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires INTEGER NOT NULL
            )
        """)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def config(provider):
    if provider not in PROVIDERS or not callable(getattr(auth, "issue_social_session", None)):
        return None
    prefix = "ZYRAVEX_OIDC_" + provider.upper()
    client = os.getenv(prefix + "_CLIENT_ID")
    secret = os.getenv(prefix + "_CLIENT_SECRET")
    origin = os.getenv("ZYRAVEX_OIDC_ORIGIN", "").rstrip("/")
    parsed = urlsplit(origin)
    if not client or not secret or not parsed.netloc or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        return None
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1") and provider != "apple"
    ):
        return None
    return client, secret, origin + "/webapp/social/" + provider + "/callback"


@router.get("/providers")
def available():
    return {"providers": [provider for provider in PROVIDERS if config(provider)]}


@router.get("/{provider}/start")
def start(provider: str, request: Request):
    configured = config(provider)
    if not configured:
        raise HTTPException(503, "This sign-in provider has not been configured.")
    client, _, callback = configured
    state, nonce, verifier, binding = (secrets.token_urlsafe(32) for _ in range(4))
    now = int(time.time())
    with connection(write=True) as db:
        db.execute("DELETE FROM webapp_social_attempts WHERE expires<=?", (now,))
        db.execute("DELETE FROM webapp_social_tickets WHERE expires<=?", (now,))
        db.execute("INSERT INTO webapp_social_attempts VALUES (?,?,?,?,?,?)",
                   (digest(state), provider, digest(binding), nonce, verifier, now + TTL))
    params = dict(client_id=client, redirect_uri=callback, response_type="code",
                  scope=PROVIDERS[provider][4], state=state, nonce=nonce)
    if provider == "apple":
        params["response_mode"] = "form_post"
    else:
        params.update(code_challenge_method="S256", code_challenge=base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode())
    response = RedirectResponse(PROVIDERS[provider][0] + "?" + urlencode(params), status_code=303)
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(BINDING, binding, httponly=True, secure=callback.startswith("https:"),
                        samesite="none" if provider == "apple" else "lax", max_age=TTL,
                        path="/webapp/social")
    return response


def claims_from_provider(provider, configured, code, attempt):
    import httpx
    import jwt

    client, secret, callback = configured
    _, endpoint, keys, issuer, _ = PROVIDERS[provider]
    data = dict(grant_type="authorization_code", client_id=client, client_secret=secret,
                redirect_uri=callback, code=code)
    if provider != "apple":
        data["code_verifier"] = attempt["verifier"]
    response = httpx.post(endpoint, data=data, timeout=10)
    response.raise_for_status()
    token = response.json()["id_token"]
    signing_key = jwt.PyJWKClient(keys, timeout=10).get_signing_key_from_jwt(token)
    claims = jwt.decode(token, signing_key.key, algorithms=["RS256"], audience=client,
                        issuer=issuer, options={"require": ["exp", "iat", "iss", "aud", "sub"]})
    if not isinstance(claims.get("nonce"), str) or not secrets.compare_digest(claims["nonce"], attempt["nonce"]):
        raise ValueError("Nonce mismatch.")
    if ("azp" in claims and claims["azp"] != client) or (
        isinstance(claims["aud"], list) and len(claims["aud"]) > 1 and claims.get("azp") != client
    ):
        raise ValueError("Invalid authorized party.")
    return claims


def consumer_for(provider, claims):
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise ValueError("Missing provider subject.")
    with connection(write=True) as db:
        existing = db.execute("""
            SELECT users.id FROM consumer_social_identities AS identity
            JOIN users ON users.id=identity.user_id
            WHERE identity.provider=? AND identity.subject=? AND users.role='consumer'
        """, (provider, subject)).fetchone()
        if existing is not None:
            return existing["id"]

        email = claims.get("email")
        verified = claims.get("email_verified")
        if not isinstance(email, str) or "@" not in email or len(email) > 254:
            raise ValueError("Provider has not supplied an email.")
        if provider != "microsoft" and verified not in (True, "true"):
            raise ValueError("Provider email is unverified.")
        email = email.strip().lower()
        # Email never links an existing account or grants elevated access.
        if db.execute("SELECT 1 FROM users WHERE email=? COLLATE NOCASE", (email,)).fetchone():
            raise ValueError("Account already exists.")
        username = "user_" + secrets.token_hex(10)
        user = db.execute("""
            INSERT INTO users(first_name,last_name,username,email,mobile,password_hash,
                              role,account_scope,organization_id)
            VALUES ('Zyravex','Consumer',?,?,NULL,'!social-only','consumer','personal',NULL)
        """, (username, email))
        db.execute("INSERT INTO consumer_social_identities VALUES (?,?,?)",
                   (provider, subject, user.lastrowid))
        return user.lastrowid


@router.get("/{provider}/callback")
@router.post("/{provider}/callback")
async def callback(provider: str, request: Request):
    from starlette.concurrency import run_in_threadpool

    configured = config(provider)
    if not configured:
        raise HTTPException(503, "This sign-in provider has not been configured.")
    params = await request.form() if request.method == "POST" else request.query_params
    state, code = params.get("state"), params.get("code")
    binding = request.cookies.get(BINDING, "")
    failed = RedirectResponse("/app/?social=failed#signin", status_code=303)
    failed.headers["Cache-Control"] = "no-store"
    failed.delete_cookie(BINDING, path="/webapp/social", secure=configured[2].startswith("https:"),
                         samesite="none" if provider == "apple" else "lax")

    if not all(isinstance(value, str) and value for value in (state, code, binding)):
        return failed
    if len(state) > 128 or len(binding) > 128 or len(code) > 8192:
        return failed

    def complete():
        now = int(time.time())
        with connection(write=True) as db:
            row = db.execute("""
                DELETE FROM webapp_social_attempts
                WHERE state=? AND provider=? AND binding=? AND expires>?
                RETURNING nonce, verifier
            """, (digest(state), provider, digest(binding), now)).fetchone()
        if row is None:
            raise ValueError("Invalid state.")
        user_id = consumer_for(provider, claims_from_provider(provider, configured, code, row))
        ticket = secrets.token_urlsafe(32)
        with connection(write=True) as db:
            db.execute("INSERT INTO webapp_social_tickets VALUES (?,?,?)", (digest(ticket), user_id, int(time.time()) + 60))
        return ticket

    import httpx
    import jwt
    try:
        ticket = await run_in_threadpool(complete)
    except (ValueError, KeyError, sqlite3.IntegrityError, httpx.HTTPError, jwt.PyJWTError):
        return failed

    response = RedirectResponse("/app/?social=complete#signin", status_code=303)
    response.headers.update(failed.headers)
    response.headers["Location"] = "/app/?social=complete#signin"
    response.set_cookie(TICKET, ticket, httponly=True, secure=configured[2].startswith("https:"),
                        samesite="lax", max_age=60, path="/webapp/social")
    return response


@router.post("/redeem")
def redeem(request: Request):
    from fastapi.responses import JSONResponse

    value = request.cookies.get(TICKET, "")
    origin = os.getenv("ZYRAVEX_OIDC_ORIGIN", "").rstrip("/")
    if not value or len(value) > 128 or request.headers.get("origin") != origin:
        raise HTTPException(401, "Social sign-in has expired.")
    if not callable(getattr(auth, "issue_social_session", None)):
        raise HTTPException(503, "Social sign-in is unavailable.")
    with connection(write=True) as db:
        row = db.execute("DELETE FROM webapp_social_tickets WHERE ticket=? AND expires>? RETURNING user_id",
                         (digest(value), int(time.time()))).fetchone()
    if row is None:
        raise HTTPException(401, "Social sign-in has expired.")
    token = auth.issue_social_session(row["user_id"])
    if not isinstance(token, str) or not token:
        raise HTTPException(403, "Unable to sign in to this account.")
    response = JSONResponse({"access_token": token}, headers={"Cache-Control": "no-store"})
    response.delete_cookie(TICKET, path="/webapp/social")
    return response
