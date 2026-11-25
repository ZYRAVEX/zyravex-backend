import sqlite3
from contextlib import closing
from io import BytesIO
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field

from backend.api.auth import current_user
from backend.api.device_workflow import permissions_for
from backend.api.image_storage import IMAGE_ROOT, SUPPORT_FOLDER, image_writes
from backend.api.roles import require_superadmin
from backend.database.init_db import DB_PATH

router = APIRouter(prefix="/support", tags=["Support"])

TicketCategory = Literal["complaint", "technical_help", "general_query"]
TicketStatus = Literal["open", "waiting_for_user", "resolved"]
ReviewStatus = Literal["pending", "approved", "rejected"]
SignedInUser = Annotated[dict, Depends(current_user)]

MAX_SQLITE_INTEGER = 2**63 - 1
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000

# Run inside the first role creation transaction so existing databases need
# no separate migration command.
SUPPORT_ROLE_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS support_roles (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL COLLATE NOCASE UNIQUE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS support_role_members (
        role_id INTEGER NOT NULL REFERENCES support_roles(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        PRIMARY KEY (role_id, user_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS support_role_members_user ON support_role_members(user_id)",
)

TICKET_SELECT = """
    SELECT id, requester_id, subject, category, status,
           review_status, reviewed_by, reviewed_at, created_at, updated_at,
           EXISTS (
               SELECT 1
               FROM support_ticket_image_files AS image
               WHERE image.ticket_id = support_tickets.id
           ) AS has_image
    FROM support_tickets
"""


class TicketCreated(BaseModel):
    id: int
    subject: str
    category: TicketCategory = "general_query"
    status: Literal["open"] = "open"
    review_status: Literal["pending"] = "pending"
    image_url: str | None = None


class TicketSummary(BaseModel):
    id: int
    requester_id: int
    subject: str
    category: TicketCategory
    status: TicketStatus
    review_status: ReviewStatus
    reviewed_by: int | None
    reviewed_at: str | None
    created_at: str
    updated_at: str
    image_url: str | None = None
    review_message: str | None = None


class TicketMessage(BaseModel):
    id: int
    sender_id: int
    message: str
    created_at: str


class TicketDetail(TicketSummary):
    messages: list[TicketMessage]


class TicketReply(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    message: str = Field(min_length=1, max_length=4000)


class TicketReplyCreated(BaseModel):
    ticket_id: int
    status: TicketStatus
    message: TicketMessage


class TicketReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]


class SupportRoleCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=80)


class SupportRole(BaseModel):
    id: int
    name: str
    member_ids: list[int] = Field(default_factory=list)


class SupportCapabilities(BaseModel):
    can_handle_support: bool


def connect_db(*, read_only: bool = False) -> sqlite3.Connection:
    mode = "ro" if read_only else "rw"
    db = sqlite3.connect(f"{DB_PATH.as_uri()}?mode={mode}", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def support_roles_exist(db: sqlite3.Connection) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'support_role_members'"
    ).fetchone() is not None


def can_handle_support(db: sqlite3.Connection, user: dict) -> bool:
    base_permission = db.execute(
        """
        SELECT 1
        FROM users AS account
        JOIN role_permissions AS grant ON grant.role_name = account.role
        WHERE account.id = ? AND grant.permission = 'support.handle'
        """,
        (user["id"],),
    ).fetchone()
    if db.execute(
        "SELECT 1 FROM sqlite_schema WHERE name = 'workflow_role_permissions'"
    ).fetchone() and "support.handle" in permissions_for(db, user["id"]):
        return True
    if base_permission is not None:
        return True

    return support_roles_exist(db) and db.execute(
        "SELECT 1 FROM support_role_members WHERE user_id = ? LIMIT 1",
        (user["id"],),
    ).fetchone() is not None


def require_support_access(db: sqlite3.Connection, user: dict) -> None:
    if not can_handle_support(db, user):
        raise HTTPException(status_code=403, detail="Support access required.")


def find_visible_ticket(
    db: sqlite3.Connection,
    ticket_id: int,
    user: dict,
) -> sqlite3.Row:
    if not 1 <= ticket_id <= MAX_SQLITE_INTEGER:
        raise HTTPException(status_code=404, detail="Support ticket not found.")

    ticket = db.execute(
        TICKET_SELECT + " WHERE id = ? AND (requester_id = ? OR ? = 1)",
        (ticket_id, user["id"], can_handle_support(db, user)),
    ).fetchone()

    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found.")

    return ticket


def image_url(ticket_id: int) -> str:
    return f"/support/tickets/{ticket_id}/image"


def ticket_payload(row: sqlite3.Row) -> dict:
    ticket = dict(row)
    has_image = ticket.pop("has_image")
    ticket["image_url"] = image_url(ticket["id"]) if has_image else None

    if ticket["review_status"] == "rejected":
        ticket["review_message"] = "Your query has been rejected."

    return ticket


def read_ticket_image(upload: UploadFile) -> tuple[str, bytes]:
    content = upload.file.read(MAX_IMAGE_BYTES + 1)

    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 5 MB or smaller.")

    try:
        with Image.open(BytesIO(content), formats=["JPEG", "PNG"]) as picture:
            if picture.width * picture.height > MAX_IMAGE_PIXELS:
                raise HTTPException(
                    status_code=422,
                    detail="Image must be 20 megapixels or smaller.",
                )

            media_type = "image/jpeg" if picture.format == "JPEG" else "image/png"
            picture.verify()

        with Image.open(BytesIO(content), formats=["JPEG", "PNG"]) as picture:
            picture.load()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
    ) as exc:
        raise HTTPException(
            status_code=422,
            detail="Upload a valid JPEG or PNG image.",
        ) from exc

    return media_type, content


@router.get("/capabilities", response_model=SupportCapabilities)
def support_capabilities(response: Response, user: SignedInUser) -> SupportCapabilities:
    with closing(connect_db(read_only=True)) as db, db:
        db.execute("BEGIN")
        allowed = can_handle_support(db, user)

    response.headers["Cache-Control"] = "no-store"
    return SupportCapabilities(can_handle_support=allowed)


@router.get(
    "/roles",
    response_model=list[SupportRole],
    dependencies=[Depends(require_superadmin)],
)
def list_support_roles(response: Response) -> list[SupportRole]:
    response.headers["Cache-Control"] = "no-store"
    with closing(connect_db(read_only=True)) as db, db:
        db.execute("BEGIN")
        if not support_roles_exist(db):
            return []

        roles = {
            row["id"]: SupportRole(**dict(row))
            for row in db.execute("SELECT id, name FROM support_roles ORDER BY name")
        }
        for row in db.execute(
            "SELECT role_id, user_id FROM support_role_members ORDER BY role_id, user_id"
        ):
            roles[row["role_id"]].member_ids.append(row["user_id"])

    return list(roles.values())


@router.post(
    "/roles",
    response_model=SupportRole,
    status_code=201,
    dependencies=[Depends(require_superadmin)],
)
def create_support_role(body: SupportRoleCreate) -> SupportRole:
    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for statement in SUPPORT_ROLE_SCHEMA:
            db.execute(statement)

        role = db.execute(
            """
            INSERT INTO support_roles (name)
            VALUES (?)
            ON CONFLICT (name) DO NOTHING
            RETURNING id, name
            """,
            (body.name,),
        ).fetchone()
        if role is None:
            raise HTTPException(status_code=409, detail="Support role already exists.")

    return SupportRole(**dict(role))


@router.put(
    "/roles/{role_id}/members/{user_id}",
    status_code=204,
    dependencies=[Depends(require_superadmin)],
)
def add_support_role_member(role_id: int, user_id: int) -> Response:
    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_support_role(db, role_id)
        if not 1 <= user_id <= MAX_SQLITE_INTEGER or db.execute(
            "SELECT 1 FROM users WHERE id = ?", (user_id,)
        ).fetchone() is None:
            raise HTTPException(status_code=404, detail="User not found.")

        db.execute(
            """
            INSERT INTO support_role_members (role_id, user_id)
            VALUES (?, ?)
            ON CONFLICT (role_id, user_id) DO NOTHING
            """,
            (role_id, user_id),
        )

    return Response(status_code=204)


@router.delete(
    "/roles/{role_id}/members/{user_id}",
    status_code=204,
    dependencies=[Depends(require_superadmin)],
)
def remove_support_role_member(role_id: int, user_id: int) -> Response:
    if not 1 <= user_id <= MAX_SQLITE_INTEGER:
        raise HTTPException(status_code=404, detail="User not found.")

    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_support_role(db, role_id)
        db.execute(
            "DELETE FROM support_role_members WHERE role_id = ? AND user_id = ?",
            (role_id, user_id),
        )

    return Response(status_code=204)


def require_support_role(db: sqlite3.Connection, role_id: int) -> None:
    if (
        not 1 <= role_id <= MAX_SQLITE_INTEGER
        or not support_roles_exist(db)
        or db.execute(
            "SELECT 1 FROM support_roles WHERE id = ?", (role_id,)
        ).fetchone() is None
    ):
        raise HTTPException(status_code=404, detail="Support role not found.")


@router.post("/tickets", response_model=TicketCreated, status_code=201)
def create_ticket(
    user: SignedInUser,
    subject: Annotated[str, Form(max_length=150)],
    description: Annotated[str, Form(max_length=4000)],
    image: Annotated[UploadFile | None, File()] = None,
) -> TicketCreated:
    subject = subject.strip()
    description = description.strip()

    if not subject or not description:
        raise HTTPException(status_code=422, detail="Enter a subject and description.")

    with closing(connect_db(read_only=True)) as db:
        if can_handle_support(db, user):
            raise HTTPException(403, "Support agents cannot create tickets.")

    attachment = read_ticket_image(image) if image is not None else None
    requester_id = user["id"]

    with image_writes() as save, closing(connect_db()) as db, db:
        ticket = db.execute(
            """
            INSERT INTO support_tickets (
                requester_id, subject, category, review_status
            )
            VALUES (?, ?, 'general_query', 'pending')
            ON CONFLICT (requester_id)
            WHERE status IN ('open', 'waiting_for_user')
            DO NOTHING
            """,
            (requester_id, subject),
        )

        if ticket.rowcount == 0:
            raise HTTPException(
                status_code=409,
                detail="You already have an unresolved support ticket.",
            )

        ticket_id = ticket.lastrowid

        db.execute(
            """
            INSERT INTO support_messages (ticket_id, sender_id, message)
            VALUES (?, ?, ?)
            """,
            (ticket_id, requester_id, description),
        )

        if attachment is not None:
            media_type, content = attachment
            filename = save(SUPPORT_FOLDER, media_type, content)
            db.execute(
                """
                INSERT INTO support_ticket_image_files (ticket_id, media_type, filename)
                VALUES (?, ?, ?)
                """,
                (ticket_id, media_type, filename),
            )

    return TicketCreated(
        id=ticket_id,
        subject=subject,
        image_url=image_url(ticket_id) if attachment is not None else None,
    )


@router.get("/tickets", response_model=list[TicketSummary])
def list_tickets(
    response: Response,
    user: SignedInUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=MAX_SQLITE_INTEGER)] = 0,
) -> list[TicketSummary]:
    with closing(connect_db(read_only=True)) as db, db:
        db.execute("BEGIN")
        tickets = db.execute(
            TICKET_SELECT + """
                WHERE requester_id = ? OR ? = 1
                ORDER BY updated_at DESC, id DESC
                LIMIT ? OFFSET ?
            """,
            (user["id"], can_handle_support(db, user), limit, offset),
        ).fetchall()

    response.headers["Cache-Control"] = "no-store"
    return [TicketSummary(**ticket_payload(ticket)) for ticket in tickets]


@router.get("/tickets/{ticket_id}", response_model=TicketDetail)
def get_ticket(
    ticket_id: int,
    response: Response,
    user: SignedInUser,
) -> TicketDetail:
    with closing(connect_db(read_only=True)) as db, db:
        db.execute("BEGIN")
        ticket = find_visible_ticket(db, ticket_id, user)
        messages = db.execute(
            """
            SELECT id, sender_id, message, created_at
            FROM support_messages
            WHERE ticket_id = ?
            ORDER BY id ASC
            """,
            (ticket_id,),
        ).fetchall()

    response.headers["Cache-Control"] = "no-store"
    return TicketDetail(
        **ticket_payload(ticket),
        messages=[TicketMessage(**dict(message)) for message in messages],
    )


@router.get("/tickets/{ticket_id}/image", response_class=Response)
def get_ticket_image(ticket_id: int, user: SignedInUser) -> Response:
    with closing(connect_db(read_only=True)) as db, db:
        db.execute("BEGIN")
        find_visible_ticket(db, ticket_id, user)

        image = db.execute(
            """
            SELECT media_type, filename
            FROM support_ticket_image_files
            WHERE ticket_id = ?
            """,
            (ticket_id,),
        ).fetchone()

    if image is None:
        raise HTTPException(status_code=404, detail="Ticket has no image.")

    try:
        content = (IMAGE_ROOT / SUPPORT_FOLDER / image["filename"]).read_bytes()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Ticket image file is missing.") from exc

    return Response(
        content=content,
        media_type=image["media_type"],
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/tickets/{ticket_id}/review", response_model=TicketSummary)
def review_ticket(
    ticket_id: int,
    body: TicketReview,
    response: Response,
    user: SignedInUser,
) -> TicketSummary:
    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_support_access(db, user)
        ticket = find_visible_ticket(db, ticket_id, user)

        if ticket["requester_id"] == user["id"]:
            raise HTTPException(403, "You cannot review your own ticket.")

        if ticket["review_status"] != "pending":
            raise HTTPException(status_code=409, detail="Ticket already reviewed.")

        next_status = "open" if body.decision == "approved" else "resolved"

        db.execute(
            """
            UPDATE support_tickets
            SET review_status = ?,
                status = ?,
                reviewed_by = ?,
                reviewed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (body.decision, next_status, user["id"], ticket_id),
        )
        updated_ticket = find_visible_ticket(db, ticket_id, user)

    response.headers["Cache-Control"] = "no-store"
    return TicketSummary(**ticket_payload(updated_ticket))


@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=TicketReplyCreated,
    status_code=201,
)
def reply_to_ticket(
    ticket_id: int,
    body: TicketReply,
    user: SignedInUser,
) -> TicketReplyCreated:
    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        ticket = find_visible_ticket(db, ticket_id, user)

        if ticket["status"] == "resolved":
            raise HTTPException(status_code=409, detail="This support ticket is closed.")

        if ticket["review_status"] != "approved":
            raise HTTPException(
                status_code=409,
                detail="Chat opens after the ticket is approved.",
            )

        next_status = (
            "open" if ticket["requester_id"] == user["id"] else "waiting_for_user"
        )

        message = db.execute(
            """
            INSERT INTO support_messages (ticket_id, sender_id, message)
            VALUES (?, ?, ?)
            RETURNING id, sender_id, message, created_at
            """,
            (ticket_id, user["id"], body.message),
        ).fetchone()

        db.execute(
            """
            UPDATE support_tickets
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (next_status, ticket_id),
        )

    return TicketReplyCreated(
        ticket_id=ticket_id,
        status=next_status,
        message=TicketMessage(**dict(message)),
    )


@router.post("/tickets/{ticket_id}/resolve", response_model=TicketSummary)
def resolve_ticket(
    ticket_id: int,
    response: Response,
    user: SignedInUser,
) -> TicketSummary:
    with closing(connect_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require_support_access(db, user)
        ticket = find_visible_ticket(db, ticket_id, user)

        if ticket["review_status"] != "approved":
            raise HTTPException(
                status_code=409,
                detail="Only approved tickets can be resolved.",
            )

        db.execute(
            """
            UPDATE support_tickets
            SET status = 'resolved', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status <> 'resolved'
            """,
            (ticket_id,),
        )
        updated_ticket = find_visible_ticket(db, ticket_id, user)

    response.headers["Cache-Control"] = "no-store"
    return TicketSummary(**ticket_payload(updated_ticket))
