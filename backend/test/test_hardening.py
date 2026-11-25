import sqlite3
import sys
import types
from pathlib import Path
from contextlib import closing

import tempfile
import unittest
from unittest.mock import patch
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_body_limits():
    from backend.api.request_limits import RequestBodyLimits

    app = FastAPI()
    app.add_middleware(RequestBodyLimits)

    @app.post("/small")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    with TestClient(app) as client:
        assert client.post("/small", content=b"ok").json() == {"size": 2}
        assert client.post("/small", content=b"x" * 65537).status_code == 413
        assert client.post("/small", content=iter([b"x" * 40000, b"x" * 40000])).status_code == 413


def exercise_login(tmp_path):
    db_path = tmp_path / "test.sqlite3"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT, mobile TEXT)")
        db.execute("INSERT INTO users VALUES(1,'test@example.com',NULL)")
    auth = types.ModuleType("backend.api.auth")
    auth.current_user = lambda: {"role": "superadmin", "id": 1}
    init = types.ModuleType("backend.database.init_db")
    init.DB_PATH = db_path
    workflow = types.ModuleType("backend.api.device_workflow")
    workflow.permissions_for = lambda db, user_id: set()
    sys.modules[auth.__name__] = auth
    sys.modules[init.__name__] = init
    sys.modules[workflow.__name__] = workflow
    from backend.api import login_security as guard

    guard.migrate()
    now = 1000
    guard.time = types.SimpleNamespace(time=lambda: now)
    keys = ("ip", "device")
    for _ in range(6):
        guard.reserve(keys)
        guard.settle(keys, 1, False)
    with unittest.TestCase().assertRaises(HTTPException) as blocked:
        guard.reserve(keys)
    assert blocked.exception.status_code == 429
    now += 360
    for _ in range(3):
        guard.reserve(keys)
        guard.settle(keys, 1, False)
    with unittest.TestCase().assertRaises(HTTPException):
        guard.check_account(1)
    assert guard.unlock(1, {"role": "superadmin", "id": 1}).status_code == 204
    guard.check_account(1)


class HardeningTests(unittest.TestCase):
    def test_upload_limits(self):
        test_body_limits()

    def test_login_policy(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules):
            exercise_login(Path(directory))


if __name__ == "__main__":
    unittest.main()
