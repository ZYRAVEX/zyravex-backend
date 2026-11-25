"""Consumer dashboard API. Run this module to initialize the dashboard tables."""

import hashlib
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, Field

from backend.api.device_workflow import AdminOnly, Input, RecordId, SignedIn, connection

router = APIRouter(tags=["Consumer Dashboard"])
RECORDING_ROOT = Path(__file__).resolve().parents[1] / "uploads" / "consumer_recordings"
DAY_SECONDS = 24 * 60 * 60
MAX_RECORDING_BYTES = 25 * 1024 * 1024
RECORDING_QUOTA_BYTES = 250 * 1024 * 1024
RECORDING_QUOTA_COUNT = 100
VIDEO_TYPES = {"video/webm": ".webm", "video/mp4": ".mp4"}


def migrate():
    with connection(write=True) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS consumer_camera_claims (
                device_id INTEGER PRIMARY KEY REFERENCES factory_devices(id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL UNIQUE,
                expires_at INTEGER NOT NULL,
                owner_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                claimed_at INTEGER
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS consumer_model_subscriptions (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                model_name TEXT NOT NULL,
                period TEXT NOT NULL CHECK(period IN ('monthly', 'annual')),
                starts_at INTEGER NOT NULL,
                ends_at INTEGER NOT NULL CHECK(ends_at > starts_at)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS consumer_recordings (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                label TEXT NOT NULL,
                media_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS consumer_recordings_expiry ON consumer_recordings(created_at)")


def timestamp():
    return int(datetime.now(timezone.utc).timestamp())


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def consumer_id(actor):
    if actor["role"] != "consumer":
        raise HTTPException(403, "A consumer account is required.")
    return actor["id"]


class PairCamera(Input):
    serial_number: str = Field(min_length=1, max_length=100)
    pairing_code: str = Field(min_length=20, max_length=100)


class Subscription(Input):
    model_name: str = Field(min_length=1, max_length=120)
    period: Literal["monthly", "annual"]
    starts_at: AwareDatetime
    ends_at: AwareDatetime


@router.get("/consumer/dashboard/profile")
def profile(actor: SignedIn):
    user_id = consumer_id(actor)
    with connection() as db:
        row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Account not found.")
        return {
            key: row[key] for key in
            ("id", "first_name", "last_name", "username", "email", "mobile", "created_at")
            if key in row.keys()
        }


@router.post("/admin/manage/devices/{device_id}/pairing-code", dependencies=AdminOnly)
def issue_pairing_code(device_id: RecordId):
    code = secrets.token_urlsafe(24)
    expires = timestamp() + DAY_SECONDS
    with connection(write=True) as db:
        device = db.execute(
            "SELECT status FROM factory_devices WHERE id = ?", (device_id,)
        ).fetchone()
        if device is None:
            raise HTTPException(404, "Device not found.")
        if device["status"] not in ("test_passed", "published"):
            raise HTTPException(409, "The device must pass testing before it can be paired.")
        updated = db.execute("""
            INSERT INTO consumer_camera_claims(device_id, code_hash, expires_at)
            VALUES (?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
                code_hash=excluded.code_hash, expires_at=excluded.expires_at
            WHERE consumer_camera_claims.owner_id IS NULL
        """, (device_id, digest(code), expires))
        if updated.rowcount != 1:
            raise HTTPException(409, "This device already has an owner.")
    return {"pairing_code": code, "expires_at": expires}


@router.get("/consumer/dashboard/devices")
def devices(actor: SignedIn):
    with connection() as db:
        return [dict(row) for row in db.execute("""
            SELECT d.id, d.serial_number, d.model_code, p.name, claims.claimed_at
            FROM consumer_camera_claims AS claims
            JOIN factory_devices AS d ON d.id=claims.device_id
            LEFT JOIN catalog_products AS p ON p.model_code=d.model_code
            WHERE claims.owner_id=?
            ORDER BY claims.claimed_at DESC, d.id DESC
        """, (consumer_id(actor),))]


@router.post("/consumer/dashboard/devices", status_code=201)
def claim_device(body: PairCamera, actor: SignedIn):
    user_id = consumer_id(actor)
    now = timestamp()
    with connection(write=True) as db:
        result = db.execute("""
            UPDATE consumer_camera_claims SET owner_id=?, claimed_at=?
            WHERE code_hash=? AND expires_at>? AND owner_id IS NULL
              AND device_id=(
                  SELECT id FROM factory_devices WHERE serial_number=?
                  AND status IN ('test_passed', 'published')
              )
            RETURNING device_id
        """, (user_id, now, digest(body.pairing_code), now, body.serial_number)).fetchone()
        if result is None:
            raise HTTPException(422, "The pairing details are invalid, expired, or already used.")
        return {"id": result["device_id"]}


@router.post("/admin/manage/users/{user_id}/model-subscriptions", status_code=201,
             dependencies=AdminOnly)
def grant_subscription(user_id: RecordId, body: Subscription):
    start, end = int(body.starts_at.timestamp()), int(body.ends_at.timestamp())
    if end <= start:
        raise HTTPException(422, "The end date must be after the start date.")
    with connection(write=True) as db:
        if db.execute("SELECT 1 FROM users WHERE id=? AND role='consumer'", (user_id,)).fetchone() is None:
            raise HTTPException(404, "Consumer not found.")
        result = db.execute("""
            INSERT INTO consumer_model_subscriptions(user_id, model_name, period, starts_at, ends_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, body.model_name, body.period, start, end))
        return {"id": result.lastrowid}


def require_active_subscription(actor, model_name: str):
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


@router.get("/consumer/dashboard/subscriptions")
def subscriptions(actor: SignedIn):
    now = timestamp()
    with connection() as db:
        return [dict(row) for row in db.execute("""
            SELECT id, model_name, period, starts_at, ends_at,
                CASE WHEN starts_at > ? THEN 'Scheduled'
                     WHEN ends_at > ? THEN 'Active' ELSE 'Expired' END AS status
            FROM consumer_model_subscriptions WHERE user_id=?
            ORDER BY ends_at DESC, id DESC
        """, (now, now, consumer_id(actor)))]


def recording_path(recording_id, media_type):
    return RECORDING_ROOT / (recording_id + VIDEO_TYPES[media_type])


def purge_expired():
    cutoff = timestamp() - DAY_SECONDS
    with connection(write=True) as db:
        expired = db.execute("""
            SELECT id, media_type FROM consumer_recordings WHERE created_at <= ?
        """, (cutoff,)).fetchall()
        for row in expired:
            try:
                recording_path(row["id"], row["media_type"]).unlink(missing_ok=True)
            except OSError:
                continue
            db.execute("DELETE FROM consumer_recordings WHERE id=?", (row["id"],))


@router.get("/consumer/dashboard/recordings")
def recordings(actor: SignedIn):
    user_id = consumer_id(actor)
    purge_expired()
    with connection() as db:
        return [dict(row) for row in db.execute("""
            SELECT id, label, size_bytes, created_at, created_at + ? AS expires_at
            FROM consumer_recordings WHERE user_id=? AND created_at>?
            ORDER BY created_at DESC, id DESC
        """, (DAY_SECONDS, user_id, timestamp() - DAY_SECONDS))]


@router.post("/consumer/dashboard/recordings", status_code=201)
def save_recording(
    actor: SignedIn,
    recording: Annotated[UploadFile, File()],
    label: Annotated[str, Form(min_length=1, max_length=120)] = "Camera recording",
):
    user_id = consumer_id(actor)
    media_type = (recording.content_type or "").split(";")[0]
    if media_type not in VIDEO_TYPES:
        raise HTTPException(422, "Recordings must be WebM or MP4.")
    content = recording.file.read(MAX_RECORDING_BYTES + 1)
    if len(content) > MAX_RECORDING_BYTES:
        raise HTTPException(413, "The recording exceeds 25 MiB.")
    valid = (content.startswith(b"\x1a\x45\xdf\xa3") if media_type == "video/webm"
             else content[4:8] == b"ftyp")
    if not valid:
        raise HTTPException(422, "The recording format does not match its content type.")
    purge_expired()
    RECORDING_ROOT.mkdir(parents=True, exist_ok=True)
    recording_id = secrets.token_hex(16)
    path = recording_path(recording_id, media_type)
    written = False
    try:
        with path.open("xb") as output:
            written = True
            output.write(content)
        with connection(write=True) as db:
            count, used_bytes = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(size_bytes), 0) FROM consumer_recordings WHERE user_id=?",
                (user_id,),
            ).fetchone()
            if count >= RECORDING_QUOTA_COUNT or used_bytes + len(content) > RECORDING_QUOTA_BYTES:
                raise HTTPException(409, "Your recording storage quota is full.")
            db.execute("INSERT INTO consumer_recordings VALUES (?, ?, ?, ?, ?, ?)",
                       (recording_id, user_id, label.strip() or "Camera recording",
                        media_type, len(content), timestamp()))
    except BaseException:
        if written:
            path.unlink(missing_ok=True)
        raise
    return {"id": recording_id}


@router.get("/consumer/dashboard/recordings/{recording_id}/download")
def download_recording(recording_id: str, actor: SignedIn):
    user_id = consumer_id(actor)
    with connection() as db:
        row = db.execute("""
            SELECT id, media_type FROM consumer_recordings
            WHERE id=? AND user_id=? AND created_at>?
        """, (recording_id, user_id, timestamp() - DAY_SECONDS)).fetchone()
        if row is None:
            raise HTTPException(404, "Recording not found or expired.")
    path = recording_path(row["id"], row["media_type"])
    if not path.is_file():
        raise HTTPException(404, "Recording file not found.")
    return FileResponse(path, media_type=row["media_type"], filename=path.name,
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


if __name__ == "__main__":
    migrate()
    purge_expired()
