import sqlite3
from contextlib import closing
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from backend.api.auth import current_user
from backend.database.init_db import DB_PATH

router = APIRouter(prefix="/roles", tags=["Roles"])


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=50, pattern=r"^[a-z][a-z0-9_]*$")
    scope: Literal["platform", "organization", "personal"]

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


def require_superadmin(
    user: Annotated[dict, Depends(current_user)],
) -> None:
    if user["role"] != "superadmin":
        raise HTTPException(status_code=403, detail="Superadmin access required.")


@router.post(
    "",
    response_model=RoleCreate,
    status_code=201,
    dependencies=[Depends(require_superadmin)],
)
def create_role(body: RoleCreate) -> RoleCreate:
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")

        with db:
            result = db.execute(
                """
                INSERT INTO roles (name, scope)
                VALUES (?, ?)
                ON CONFLICT(name) DO NOTHING
                """,
                (body.name, body.scope),
            )

            if result.rowcount == 0:
                raise HTTPException(status_code=409, detail="Role already exists.")

    return body