"""The server terminal: recent backend log lines for administrators."""

import os
import platform
import sys
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from backend.api.device_workflow import AdminOnly
from backend.services import logbuffer

router = APIRouter(tags=["Server terminal"], dependencies=AdminOnly)


@router.get("/admin/logs")
def logs(after: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=2000)] = 500,
         level: Literal["", "debug", "info", "warning", "error"] = "", q: Annotated[str, Query(max_length=200)] = "",
         hide_static: bool = False) -> dict:
    """Pass the last `last_seq` you received as `after` to get only newer lines."""
    result = logbuffer.read(after, limit, level, q, hide_static)
    result["process"] = {"pid": os.getpid(), "python": sys.version.split()[0], "platform": platform.system()}
    return result
