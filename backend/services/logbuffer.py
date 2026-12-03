"""Keeps the most recent backend log lines in memory so administrators can watch them live.

What is captured: everything the Python `logging` system emits (uvicorn's access and error logs,
the app's own loggers) plus anything the app prints to stdout. Each line gets a rising sequence
number so the browser can ask only for what is new.

Safe by design: secrets in URLs (OAuth codes, tokens, passwords) are redacted before storing, and
the constant background polling of the app itself is not stored, so it can't push real lines out.
One buffer per process: with several workers, each worker has its own.
"""

import logging
import re
import sys
import threading
import time
from collections import deque

CAPACITY = 5000
LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}

# Lines about the app polling itself. Skipped so they don't bury real activity.
NOISE = re.compile(r'"GET /(workspace/manifest|webapp/status|health|admin/logs)[ ?/]')
REDACT = re.compile(r"(?i)\b(code|state|token|access_token|id_token|refresh_token|password|secret|key)=[^&\s\"']+")
STATUS = re.compile(r'" (\d{3})\b')
STATIC = re.compile(r'"(GET|HEAD) /app/')  # the web app's own files (scripts, styles, images)
UVICORN_LINE = re.compile(r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL):\s")

_lock = threading.Lock()
_entries: deque = deque(maxlen=CAPACITY)
_seq = 0
_started = time.time()
_installed = False


def add(level: str, source: str, message: str) -> None:
    global _seq
    message = REDACT.sub(lambda m: m.group(1) + "=[redacted]", message.rstrip())
    if not message or NOISE.search(message):
        return
    if source == "uvicorn.access":  # colour by HTTP status
        status = STATUS.search(message)
        if status:
            code = int(status.group(1))
            level = "ERROR" if code >= 500 else "WARNING" if code >= 400 else level
    with _lock:
        _seq += 1
        _entries.append({"seq": _seq, "time": time.time(), "level": level, "source": source, "message": message})


def read(after: int = 0, limit: int = 500, level: str = "", q: str = "", hide_static: bool = False) -> dict:
    minimum = LEVELS.get(level.upper(), 0)
    needle = q.lower()
    with _lock:
        snapshot = list(_entries)
        last = _seq
    if after:
        snapshot = [e for e in snapshot if e["seq"] > after]
    snapshot = [e for e in snapshot
                if LEVELS.get(e["level"], 20) >= minimum and (not needle or needle in (e["message"] + " " + e["source"]).lower())
                and not (hide_static and STATIC.search(e["message"]))]
    return {"entries": snapshot[-limit:], "last_seq": last, "capacity": CAPACITY,
            "uptime_seconds": int(time.time() - _started)}


class BufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = record.getMessage()
            if record.exc_info:
                text += "\n" + (self.formatter or logging.Formatter()).formatException(record.exc_info)
            add(record.levelname, record.name, text)
        except Exception:  # logging must never break the app
            pass


class StdoutTee:
    """Passes everything through to the real stdout and also records complete lines."""

    def __init__(self, stream):
        self._stream, self._partial = stream, ""

    def write(self, text):
        written = self._stream.write(text)
        self._partial += text
        *lines, self._partial = self._partial.split("\n")
        for line in lines:
            if line.strip() and not UVICORN_LINE.match(line):  # uvicorn's own lines arrive via logging
                add("INFO", "stdout", line)
        return written

    def __getattr__(self, name):
        return getattr(self._stream, name)


def install() -> None:
    """Start capturing. Safe to call more than once."""
    global _installed
    if _installed:
        return
    _installed = True
    handler = BufferHandler()
    root = logging.getLogger()
    if not root.handlers:  # keep Python's default "warnings go to the console" behaviour
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        root.addHandler(console)
    root.addHandler(handler)
    logging.getLogger("backend").setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.access"):  # these don't propagate to the root logger
        logging.getLogger(name).addHandler(handler)
    if not isinstance(sys.stdout, StdoutTee):
        sys.stdout = StdoutTee(sys.stdout)
    add("INFO", "logbuffer", "Log capture started.")
