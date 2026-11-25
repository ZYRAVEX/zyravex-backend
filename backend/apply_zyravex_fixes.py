"""Apply targeted changes to the Zyravex Python checkout from its root."""

import argparse
import ast
from pathlib import Path


def replace(source, old, new):
    if new in source:
        return source
    if source.count(old) != 1:
        raise ValueError(f"Expected one match for {old.splitlines()[0]!r}")
    return source.replace(old, new, 1)


def admin(source):
    source = replace(source, 'role = "operator"\n            scope', 'role = "admin" if "account_scope" in known else "operator"\n            scope')
    old = 'price_minor: Annotated[int, Form(ge=0, le=2**63 - 1)] = 0'
    source = replace(source, old, 'price_minor: Annotated[int | None, Form(ge=0, le=2**63 - 1)] = None')
    source = replace(source, 'SET name = ?, description = ?, price_minor = ?', 'SET name = ?, description = ?, price_minor = COALESCE(?, price_minor)')
    source = replace(source, 'mobile = ?,\n                    password_hash', 'mobile = CASE WHEN ? THEN ? ELSE mobile END,\n                    password_hash')
    source = replace(source, '                    mobile_value(body.mobile),\n                    new_hash,', '                    "mobile" in body.model_fields_set,\n                    mobile_value(body.mobile),\n                    new_hash,')
    source = replace(source, '        paths = [', '''        claims_table = db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='consumer_camera_claims'"
        ).fetchone()
        if claims_table and db.execute(
            "SELECT 1 FROM consumer_camera_claims WHERE device_id=? AND owner_id IS NOT NULL",
            (device_id,),
        ).fetchone():
            raise HTTPException(409, "A consumer-owned device cannot be deleted.")

        paths = [''')
    source = replace(source, '        db.execute("INSERT OR IGNORE INTO disabled_accounts VALUES (?)", (user_id,))', '''        from secrets import token_hex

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
        db.execute("INSERT OR IGNORE INTO disabled_accounts VALUES (?)", (user_id,))''')
    return source


def support(source):
    source = replace(source, '    attachment = read_ticket_image(image) if image is not None else None', '''    with closing(connect_db(read_only=True)) as db:
        if can_handle_support(db, user):
            raise HTTPException(403, "Support agents cannot create tickets.")

    attachment = read_ticket_image(image) if image is not None else None''')
    source = replace(source, '        if ticket["review_status"] != "pending":', '''        if ticket["requester_id"] == user["id"]:
            raise HTTPException(403, "You cannot review your own ticket.")

        if ticket["review_status"] != "pending":''')
    return source


def auth(source):
    source = replace(source, 'from fastapi import APIRouter, Depends, HTTPException, Response',
                     'from fastapi import APIRouter, Depends, HTTPException, Request, Response')
    old = '''def login_route(body: LoginRequest, response: Response) -> LoginResponse:
    identifier = resolve_login_identifier(body.identifier)
    token = login(identifier, body.password.get_secret_value())

    if token is None:
        raise HTTPException(status_code=401, detail="Invalid credentials.")

    if active_session_user(token) is None:
        revoke_session(token)
        raise HTTPException(status_code=401, detail="Invalid credentials.")
'''
    new = '''def login_route(body: LoginRequest, response: Response, request: Request) -> LoginResponse:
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
    except HTTPException as exc:
        exc.headers = {**(exc.headers or {}), "Set-Cookie": response.headers["set-cookie"]}
        raise
'''
    return replace(source, old, new)


def workflow(source):
    source = replace(source, '"catalog.edit", "support.handle"]', '"catalog.edit", "support.handle", "security.unlock"]')
    source = replace(source, '"catalog.edit", "support.handle")', '"catalog.edit", "support.handle", "security.unlock")')
    source = replace(source, 'Field(max_length=5)', 'Field(max_length=6)')
    return source.replace('- {"support.handle"}', '- {"support.handle", "security.unlock"}')


def consumer(source):
    source = replace(source, 'MAX_RECORDING_BYTES = 25 * 1024 * 1024', """MAX_RECORDING_BYTES = 25 * 1024 * 1024
RECORDING_QUOTA_BYTES = 250 * 1024 * 1024
RECORDING_QUOTA_COUNT = 100""")
    source = replace(source, '            db.execute("INSERT INTO consumer_recordings VALUES', """            count, used_bytes = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(size_bytes), 0) FROM consumer_recordings WHERE user_id=?",
                (user_id,),
            ).fetchone()
            if count >= RECORDING_QUOTA_COUNT or used_bytes + len(content) > RECORDING_QUOTA_BYTES:
                raise HTTPException(409, "Your recording storage quota is full.")
            db.execute("INSERT INTO consumer_recordings VALUES""")
    source = replace(source, '@router.get("/consumer/dashboard/subscriptions")', """def require_active_subscription(actor, model_name: str):
    user_id = consumer_id(actor)
    now = timestamp()
    with connection() as db:
        active = db.execute(
            "SELECT 1 FROM consumer_model_subscriptions "
            "WHERE user_id=? AND model_name=? AND starts_at<=? AND ends_at>?",
            (user_id, model_name, now, now),
        ).fetchone()
    if active is None:
        raise HTTPException(403, "An active subscription for this model is required.")


@router.get("/consumer/dashboard/models/{model_name}/access")
def model_access(model_name: str, actor: SignedIn):
    require_active_subscription(actor, model_name)
    return {"allowed": True}


@router.get("/consumer/dashboard/subscriptions")""")
    return source


def main(source):
    source = replace(source, 'from fastapi import FastAPI', '''from fastapi import FastAPI
from backend.api.login_security import router as login_security_router
from backend.api.request_limits import RequestBodyLimits''')
    tree = ast.parse(source)
    app = next(node for node in tree.body if isinstance(node, ast.Assign)
               and any(isinstance(target, ast.Name) and target.id == "app" for target in node.targets))
    insertion = "app.add_middleware(RequestBodyLimits)\napp.include_router(login_security_router)\n"
    if insertion not in source:
        lines = source.splitlines(keepends=True)
        lines.insert(app.end_lineno, "\n" + insertion)
        source = "".join(lines)
    return source


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    options = parser.parse_args()
    changes = {
        "backend/api/admin_management.py": admin,
        "backend/api/support.py": support,
        "backend/api/auth.py": auth,
        "backend/api/device_workflow.py": workflow,
        "backend/main.py": main,
        "backend/api/consumer_dashboard.py": consumer,
    }
    pending = {}
    for name, transform in changes.items():
        path = Path(name)
        before = path.read_text(encoding="utf-8")
        try:
            after = transform(before)
            ast.parse(after, filename=name)
        except (ValueError, SyntaxError, StopIteration) as exc:
            parser.exit(1, f"{name}: {exc}. Source files were not changed.\n")
        if after != before:
            pending[path] = after
    for path, source in pending.items():
        if options.apply:
            path.write_text(source, encoding="utf-8", newline="\n")
        print(f"{'Updated' if options.apply else 'Ready'}: {path}")
    if not pending:
        print("All targeted changes are already present.")


if __name__ == "__main__":
    run()
