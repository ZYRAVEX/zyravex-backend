import sqlite3
from contextlib import closing
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.api.auth import current_user
from backend.database.init_db import DB_PATH

router = APIRouter(prefix="/support", tags=["Support"])

TicketCategory = Literal["complaint", "technical_help", "general_query"]


class TicketCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    subject: str = Field(min_length=1, max_length=150)
    category: TicketCategory
    message: str = Field(min_length=1, max_length=4000)


class TicketCreated(BaseModel):
    id: int
    subject: str
    category: TicketCategory
    status: Literal["open"] = "open"


@router.post(
    "/tickets",
    response_model=TicketCreated,
    status_code=status.HTTP_201_CREATED,
)
def create_ticket(
    body: TicketCreate,
    user: Annotated[dict, Depends(current_user)],
) -> TicketCreated:
    requester_id = user["id"]

    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")

        with db:
            ticket = db.execute(
                """
                INSERT INTO support_tickets (requester_id, subject, category)
                VALUES (?, ?, ?)
                ON CONFLICT (requester_id)
                WHERE status IN ('open', 'waiting_for_user')
                DO NOTHING
                """,
                (requester_id, body.subject, body.category),
            )

            if ticket.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "You already have an unresolved support ticket. "
                        "Please reply in your existing ticket."
                    ),
                )

            ticket_id = ticket.lastrowid
            db.execute(
                """
                INSERT INTO support_messages (ticket_id, sender_id, message)
                VALUES (?, ?, ?)
                """,
                (ticket_id, requester_id, body.message),
            )

    return TicketCreated(
        id=ticket_id,
        subject=body.subject,
        category=body.category,
    )