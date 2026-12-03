"""Maintenance mode: a public status endpoint, an admin switch, and the gate that
turns the whole API away (except for administrators) while the switch is on."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import JSONResponse

from backend.api.auth import current_user
from backend.api.roles import require_superadmin
from backend.services.settings import maintenance_state, set_maintenance

router = APIRouter(tags=["Maintenance"])

# Always reachable, even in maintenance: the app shell, the status check, sign-in
# (which itself refuses non-admins) and sign-out.
OPEN_PREFIXES = ("/app", "/health", "/webapp/status", "/auth/login", "/auth/logout",
                 "/docs", "/redoc", "/openapi.json", "/test")


class MaintenanceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enabled: bool = Field(strict=True)
    message: str = Field(default="", max_length=300)


def public_view(state: dict) -> dict:
    return {"maintenance": state["enabled"], "message": state["message"] if state["enabled"] else ""}


@router.get("/webapp/status")
def status(response: Response) -> dict:
    """Public: lets every visitor's browser learn whether the site is in maintenance."""
    response.headers["Cache-Control"] = "no-store"
    return public_view(maintenance_state())


@router.get("/admin/maintenance", dependencies=[Depends(require_superadmin)])
def read_maintenance() -> dict:
    state = maintenance_state(fresh=True)
    return {"enabled": state["enabled"], "message": state["message"], "updated_at": state["updated_at"]}


@router.put("/admin/maintenance", dependencies=[Depends(require_superadmin)])
def update_maintenance(body: MaintenanceUpdate, admin: Annotated[dict, Depends(current_user)]) -> dict:
    current = maintenance_state(fresh=True)
    message = body.message or current["message"]
    state = set_maintenance(body.enabled, message, admin["id"])
    return {"enabled": state["enabled"], "message": state["message"], "updated_at": state["updated_at"]}


class MaintenanceGate:
    """ASGI middleware. While maintenance is on, only a signed-in superadmin gets through."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not maintenance_state()["enabled"]:
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        if scope["method"] == "OPTIONS" or any(path == p or path.startswith(p + "/") for p in OPEN_PREFIXES):
            await self.app(scope, receive, send)
            return

        if await self._is_admin(scope):
            await self.app(scope, receive, send)
            return

        state = maintenance_state()
        await JSONResponse(
            {"detail": state["message"], "maintenance": True},
            status_code=503,
            headers={"Retry-After": "60", "Cache-Control": "no-store"},
        )(scope, receive, send)

    @staticmethod
    async def _is_admin(scope) -> bool:
        from backend.api.auth import active_session_user

        header = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return False
        user = active_session_user(token.strip())
        return bool(user and user["role"] == "superadmin")
