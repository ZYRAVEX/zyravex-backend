"""A read-only window onto the SQLite database, for administrators.

    GET /admin/database                            file info and every table with its row count
    GET /admin/database/tables/{name}              columns, keys, indexes and relationships
    GET /admin/database/tables/{name}/rows         rows, with search, sort, filter and paging
    GET /admin/database/tables/{name}/export       the whole table as CSV

Safety:
  * the connection is opened read-only AND with PRAGMA query_only, so nothing can be written;
  * table and column names are checked against the real schema before they reach SQL, and
    quoted; visitor text only ever travels as a bound parameter;
  * columns that hold secrets (password hashes, token hashes ...) are never sent: the value
    is replaced by a "hidden" marker, in rows and in CSV, and they are not searched;
  * binary values are summarised, not sent.
"""

import csv
import io
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.api.device_workflow import AdminOnly
from backend.database.init_db import DB_PATH

router = APIRouter(tags=["Database browser"], dependencies=AdminOnly)

SECRET_COLUMN = re.compile(r"password|passwd|hash|secret|token|salt|otp", re.I)
MAX_TEXT = 2000
MAX_LIMIT = 200
HIDDEN = {"hidden": True}


@contextmanager
def reader():
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only = ON")
        yield db


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def tables(db) -> dict[str, str]:
    """{name: 'table' | 'view'} for everything a person may browse."""
    return {r["name"]: r["type"] for r in db.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY name")}


def known_table(db, name: str) -> str:
    if name not in tables(db):
        raise HTTPException(404, "No such table.")
    return name


def columns_of(db, table: str) -> list[sqlite3.Row]:
    return db.execute(f"PRAGMA table_info({quote(table)})").fetchall()


def cell(value, column: str):
    if SECRET_COLUMN.search(column):
        return None if value is None else HIDDEN
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"blob": len(value)}
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + "…"
    return value


def count(db, table: str) -> int:
    try:
        return db.execute(f"SELECT COUNT(*) FROM {quote(table)}").fetchone()[0]
    except sqlite3.Error:
        return 0


@router.get("/admin/database")
def overview() -> dict:
    with reader() as db:
        kinds = tables(db)
        listing = [{"name": n, "kind": k, "rows": count(db, n), "columns": len(columns_of(db, n))} for n, k in kinds.items()]
        wal = DB_PATH.with_name(DB_PATH.name + "-wal")
        return {
            "file": DB_PATH.name,
            "size_bytes": os.path.getsize(DB_PATH) + (os.path.getsize(wal) if wal.exists() else 0),
            "sqlite_version": sqlite3.sqlite_version,
            "journal_mode": db.execute("PRAGMA journal_mode").fetchone()[0],
            "page_size": db.execute("PRAGMA page_size").fetchone()[0],
            "tables": listing,
            "total_rows": sum(t["rows"] for t in listing),
        }


@router.get("/admin/database/tables/{name}")
def structure(name: str) -> dict:
    with reader() as db:
        name = known_table(db, name)
        cols = columns_of(db, name)
        foreign = [{"from": r["from"], "table": r["table"], "to": r["to"]}
                   for r in db.execute(f"PRAGMA foreign_key_list({quote(name)})")]
        indexes = []
        for idx in db.execute(f"PRAGMA index_list({quote(name)})"):
            fields = [r["name"] for r in db.execute(f"PRAGMA index_info({quote(idx['name'])})")]
            indexes.append({"name": idx["name"], "unique": bool(idx["unique"]), "columns": fields})
        referenced_by = []
        for other in tables(db):
            for r in db.execute(f"PRAGMA foreign_key_list({quote(other)})"):
                if r["table"] == name:
                    referenced_by.append({"table": other, "from": r["from"], "to": r["to"]})
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()["sql"]
        return {
            "name": name, "kind": tables(db)[name], "rows": count(db, name), "create_sql": sql,
            "columns": [{"name": c["name"], "type": c["type"] or "", "not_null": bool(c["notnull"]),
                         "default": c["dflt_value"], "primary_key": bool(c["pk"]),
                         "secret": bool(SECRET_COLUMN.search(c["name"]))} for c in cols],
            "foreign_keys": foreign, "indexes": indexes, "referenced_by": referenced_by,
        }


def like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def where_clause(db, table: str, q: str, filter_col: str, filter_val: str):
    cols = [c["name"] for c in columns_of(db, table)]
    clauses, args = [], []
    if filter_col:
        if filter_col not in cols or SECRET_COLUMN.search(filter_col):
            raise HTTPException(422, "Unknown column to filter by.")
        clauses.append(f"CAST({quote(filter_col)} AS TEXT) = ?")
        args.append(filter_val)
    if q:
        searchable = [c for c in cols if not SECRET_COLUMN.search(c)]
        if searchable:
            clauses.append("(" + " OR ".join(f"CAST({quote(c)} AS TEXT) LIKE ? ESCAPE '\\'" for c in searchable) + ")")
            args += [like(q)] * len(searchable)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", args


@router.get("/admin/database/tables/{name}/rows")
def rows(name: str, q: Annotated[str, Query(max_length=200)] = "", sort: Annotated[str, Query(max_length=100)] = "",
         direction: Literal["asc", "desc"] = "asc", filter_col: Annotated[str, Query(max_length=100)] = "",
         filter_val: Annotated[str, Query(max_length=500)] = "",
         limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 50, offset: Annotated[int, Query(ge=0, le=10**8)] = 0) -> dict:
    with reader() as db:
        name = known_table(db, name)
        cols = [c["name"] for c in columns_of(db, name)]
        where, args = where_clause(db, name, q.strip(), filter_col, filter_val)
        order = ""
        if sort:
            if sort not in cols or SECRET_COLUMN.search(sort):
                raise HTTPException(422, "Unknown column to sort by.")
            order = f" ORDER BY {quote(sort)} {'DESC' if direction == 'desc' else 'ASC'}"
        total = db.execute(f"SELECT COUNT(*) FROM {quote(name)}{where}", args).fetchone()[0]
        data = db.execute(f"SELECT * FROM {quote(name)}{where}{order} LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
        return {"columns": cols, "total": total, "limit": limit, "offset": offset,
                "rows": [[cell(row[c], c) for c in cols] for row in data]}


@router.get("/admin/database/tables/{name}/export")
def export(name: str) -> StreamingResponse:
    with reader() as db:
        name = known_table(db, name)
        cols = [c["name"] for c in columns_of(db, name)]
        data = db.execute(f"SELECT * FROM {quote(name)}").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(cols)
    for row in data:
        values = []
        for c in cols:
            v = cell(row[c], c)
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
                v = "'" + v  # stop spreadsheets from running a stored value as a formula
            values.append("" if v is None else "[hidden]" if v == HIDDEN else f"[binary {v['blob']} bytes]" if isinstance(v, dict) else v)
        writer.writerow(values)
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}.csv"', "Cache-Control": "no-store"})
