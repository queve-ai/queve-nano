"""Files and batches, with the API of OpenAI."""

import asyncio
import hashlib
import hmac
import json
import mimetypes
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

import httpx2
from nano.crypto import decrypt, encrypt
from nano.database import Pool
from nano.metrics import line
from psycopg.types.json import Jsonb
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from starlette.routing import Route

from nano_batches import media
from nano_batches.batch_file import ENDPOINTS, TYPES
from nano_batches.settings import Settings
from nano_batches.worker import Worker

Row = dict[str, Any]
WINDOWS = {f"{hours}h": hours for hours in range(24, 169)} | {
    f"{days}d": days * 24 for days in range(1, 8)
}
MAX_METADATA = 16_000
# LiteLLM gives this person to the keys that have none.
NOBODY = "default_user_id"
OUTPUT, ERRORS = "file-output-", "file-errors-"


def pool(request: Request) -> Pool:
    result: Pool = request.app.state.pool
    return result


def settings(request: Request) -> Settings:
    result: Settings = request.app.state.settings
    return result


async def authenticate(request: Request) -> tuple[str, str]:
    """The key of the request and its owner: the person, or the key if it has none."""
    key, owner, _ = await identify(request)
    return key, owner


async def identify(request: Request) -> tuple[str, str, list[str] | None]:
    """Also the types of model that the key can use, if somebody has chosen them. The gateway looks
    at them in each request: see litellm/catalogue.py."""
    kind, _, key = request.headers.get("Authorization", "").partition(" ")
    if kind.lower() != "bearer" or not key:
        raise HTTPException(401, "A key is needed: `Authorization: Bearer sk-...`")
    gateway: httpx2.AsyncClient = request.app.state.gateway
    answer = await gateway.get("/key/info", headers={"Authorization": f"Bearer {key}"})
    if answer.status_code in {401, 403}:
        raise HTTPException(401, "The key is not valid, or it has expired.")
    # Any other: for example, the master key, which is not a key of anybody.
    if answer.status_code != 200:  # noqa: PLR2004
        raise HTTPException(503 if answer.is_server_error else 403, "This key cannot be used.")
    info = answer.json()["info"]
    person, metadata = info.get("user_id"), info.get("metadata") or {}
    types = metadata.get("types")
    if metadata.get("consumer"):  # they are in the project
        answer = await gateway.get("/api/v1/key", headers={"Authorization": f"Bearer {key}"})
        if answer.status_code != 200:  # noqa: PLR2004
            raise HTTPException(503, "The gateway is busy. Try again later.")
        types = answer.json()["data"]["types"]
    if person and person != NOBODY:
        return key, f"person:{person}", types
    return key, f"key:{hashlib.sha256(key.encode()).hexdigest()}", types


def timestamp(value: datetime | None) -> int | None:
    return int(value.timestamp()) if value else None


def new_id(prefix: str) -> str:
    return prefix + secrets.token_hex(16)


def missing(what: str) -> HTTPException:
    return HTTPException(404, f"There is no such {what}.")


# Files


FILE = """
    SELECT id, filename, created_at, kind, coalesce(size, length(content)) AS bytes,
    CASE WHEN batch_id IS NOT NULL THEN 'batch_output'
        WHEN kind IS NOT NULL THEN 'user_data' ELSE 'batch' END AS purpose
    FROM files
"""


def file_object(row: Row, days: int) -> Row:
    days += media.KEEP if row["purpose"] == "user_data" else 0
    return {
        "id": row["id"],
        "object": "file",
        "bytes": row["bytes"],
        "created_at": timestamp(row["created_at"]),
        "expires_at": timestamp(row["created_at"] + timedelta(days=days)),
        "filename": row["filename"],
        "purpose": row["purpose"],
        "status": "processed",
    }


async def create_file(request: Request) -> Response:
    _, owner = await authenticate(request)
    limit = settings(request).max_bytes
    too_large = HTTPException(413, f"A file can have up to {limit // 1_000_000} MB.")
    # Before reading it. A form is a little larger than its file.
    length = request.headers.get("Content-Length", "")
    if not length.isdigit():
        raise HTTPException(411, "The size of the request is needed.")
    if int(length) > limit + 100_000:
        raise too_large
    async with request.form(max_files=1, max_fields=10) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(400, "The field `file` is needed.")
        purpose = form.get("purpose")
        if purpose not in {"batch", "user_data"}:
            message = "`purpose` can be `batch`, or `user_data` for what its requests use."
            raise HTTPException(400, message)
        content = await file.read()
        name = (file.filename or "file.jsonl").replace("\0", "")
    if len(content) > limit:
        raise too_large
    on_disk = purpose == "user_data"
    if on_disk and media.is_full():
        raise HTTPException(503, "There is no room for more files now.")
    kind = (mimetypes.guess_type(name)[0] or "application/octet-stream") if on_disk else None
    identifier = new_id("file-")
    async with pool(request).connection() as connection:
        await connection.execute(
            "INSERT INTO files (id, owner, filename, content, kind, size)"
            " VALUES (%s, %s, %s, %b, %s, %s)",
            (identifier, owner, name, None if on_disk else content, kind, len(content)),
        )
        cursor = await connection.execute(FILE + " WHERE id = %s", (identifier,))
        row = await cursor.fetchone()
    assert row  # noqa: S101
    if on_disk:
        # After its row: the worker deletes the files that have none.
        await asyncio.to_thread((media.DIRECTORY / identifier).write_bytes, content)
    return JSONResponse(file_object(row, settings(request).retention_days))


async def find_file(request: Request, owner: str) -> Row:
    """An uploaded file, or one of the two with the results of a batch."""
    name = request.path_params["id"]
    async with pool(request).connection() as connection:
        for prefix, ok in ((OUTPUT, True), (ERRORS, False)):
            if name.startswith(prefix):
                cursor = await connection.execute(
                    "SELECT b.id AS batch_id, b.ended_at AS created_at,"
                    " coalesce(sum(octet_length(r.result) + 1), 0)::bigint AS bytes"
                    " FROM batches b JOIN requests r ON r.batch_id = b.id AND r.ok = %s"
                    " WHERE b.id = %s AND b.owner = %s AND b.ended_at IS NOT NULL GROUP BY b.id",
                    (ok, f"batch_{name.removeprefix(prefix)}", owner),
                )
                row = await cursor.fetchone()
                if row:
                    filename = f"{row['batch_id']}_{'output' if ok else 'error'}.jsonl"
                    return {
                        **row,
                        "id": name,
                        "filename": filename,
                        "purpose": "batch_output",
                        "ok": ok,
                    }
        cursor = await connection.execute(
            FILE + " WHERE id = %s AND owner = %s",
            (name, owner),
        )
        row = await cursor.fetchone()
    if not row:
        raise missing("file")
    return row


async def get_file(request: Request) -> Response:
    _, owner = await authenticate(request)
    row = await find_file(request, owner)
    return JSONResponse(file_object(row, settings(request).retention_days))


async def list_files(request: Request) -> Response:
    """Only the uploaded ones: each batch says which are its results."""
    _, owner = await authenticate(request)
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            FILE + " WHERE owner = %s AND batch_id IS NULL ORDER BY created_at DESC, id LIMIT 1000",
            (owner,),
        )
        rows = await cursor.fetchall()
    data = [file_object(row, settings(request).retention_days) for row in rows]
    return JSONResponse({"object": "list", "data": data, "has_more": False})


async def delete_file(request: Request) -> Response:
    """A batch that has already read it is not affected."""
    _, owner = await authenticate(request)
    name = request.path_params["id"]
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            "DELETE FROM files WHERE id = %s AND owner = %s", (name, owner)
        )
    if not cursor.rowcount:
        raise missing("file")
    (media.DIRECTORY / name).unlink(missing_ok=True)
    return JSONResponse({"id": name, "object": "file", "deleted": True})


async def results(database: Pool, batch: str, ok: bool) -> AsyncIterator[str]:
    async with (
        database.connection() as connection,
        connection.transaction(),
        connection.cursor(name="results") as cursor,
    ):
        cursor.itersize = 200
        await cursor.execute(
            "SELECT result FROM requests WHERE batch_id = %s AND ok = %s ORDER BY line",
            (batch, ok),
        )
        async for row in cursor:
            yield row["result"] + "\n"


async def download_file(request: Request) -> Response:
    _, owner = await authenticate(request)
    row = await find_file(request, owner)
    if "batch_id" in row:
        lines = results(pool(request), row["batch_id"], row["ok"])
        return StreamingResponse(lines, media_type="application/octet-stream")
    if row["kind"]:
        path = media.DIRECTORY / row["id"]
        if not path.exists():
            raise missing("file")
        # Never shown as a page: a browser would run what somebody else has made.
        return FileResponse(path, media_type=row["kind"], filename=row["filename"])
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            "SELECT content FROM files WHERE id = %s", (row["id"],), binary=True
        )
        found = await cursor.fetchone()
    if not found:
        raise missing("file")
    return Response(found["content"], media_type="application/octet-stream")


# Batches

BATCH = """
    SELECT b.*,
        count(*) FILTER (WHERE r.ok) AS completed,
        count(*) FILTER (WHERE NOT r.ok) AS failed,
        -- What Worker.end writes of the ones that were not tried.
        count(*) FILTER (WHERE CASE WHEN NOT r.ok
            THEN starts_with(r.result::json #>> '{error,code}', 'batch_') ELSE false END)
            AS not_done
    FROM batches b LEFT JOIN requests r ON r.batch_id = b.id AND r.ok IS NOT NULL
"""


def batch_object(row: Row) -> Row:
    suffix = row["id"].removeprefix("batch_")
    status, ended = row["status"], timestamp(row["ended_at"])
    errors = {"object": "list", "data": row["errors"]} if row["errors"] else None
    paused = None
    if status == "in_progress" and row["paused_for"]:
        paused = {"reason": row["paused_for"], "until": timestamp(row["paused_until"])}
    return {
        "id": row["id"],
        "object": "batch",
        "endpoint": row["endpoint"],
        "model": row["model"],
        "errors": errors,
        "input_file_id": row["input_file_id"],
        "completion_window": row["completion_window"],
        "status": status,
        "output_file_id": OUTPUT + suffix if ended and row["completed"] else None,
        "error_file_id": ERRORS + suffix if ended and row["failed"] else None,
        "created_at": timestamp(row["created_at"]),
        "in_progress_at": timestamp(row["started_at"]),
        "expires_at": timestamp(row["expires_at"]),
        "finalizing_at": ended if status == "completed" else None,
        "completed_at": ended if status == "completed" else None,
        "failed_at": ended if status == "failed" else None,
        "expired_at": ended if status == "expired" else None,
        "cancelling_at": timestamp(row["cancelling_at"]),
        "cancelled_at": ended if status == "cancelled" else None,
        "request_counts": {
            "total": row["total"],
            "completed": row["completed"],
            "failed": row["failed"],
        },
        "metadata": row["metadata"],
        # OpenAI does not have these. The ones that were not tried, because it was cancelled or its
        # time ended: as in OpenAI, they are in `failed` too.
        "not_done": row["not_done"],
        "paused": paused,
    }


async def find_batch(request: Request, name: str, owner: str) -> Row:
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            BATCH + "WHERE b.id = %s AND b.owner = %s GROUP BY b.id", (name, owner)
        )
        row = await cursor.fetchone()
    if not row:
        raise missing("batch")
    return row


async def create_batch(request: Request) -> Response:
    key, owner, types = await identify(request)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(400, "The request must be a JSON object.")
    if body.get("endpoint") not in ENDPOINTS:
        raise HTTPException(400, f"`endpoint` must be one of: {', '.join(ENDPOINTS)}")
    window = body.get("completion_window")
    if window not in WINDOWS:
        raise HTTPException(400, "`completion_window` must be from `24h` to `7d`.")
    metadata = body.get("metadata")
    text = json.dumps(metadata)
    if not isinstance(metadata, dict | None) or len(text) > MAX_METADATA or "\\u0000" in text:
        raise HTTPException(400, "`metadata` must be a small object.")
    name = new_id("batch_")
    said = request.headers.get("x-nano-service", "")
    of_a_service = hmac.compare_digest(said.encode(), settings(request).service_token.encode())
    # Now, and not when each request fails.
    if types is not None and not of_a_service and not TYPES[body["endpoint"]] & set(types):
        kind = " or ".join(sorted(TYPES[body["endpoint"]]))
        message = (
            f"The owners of this project do not let this key use the models of the type {kind}."
        )
        raise HTTPException(403, message)
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            "INSERT INTO batches"
            " (id, owner, key, endpoint, input_file_id, completion_window, metadata, of_a_service,"
            " expires_at)"
            " SELECT %s, %s, %s, %s, id, %s, %s, %s, now() + make_interval(hours => %s)"
            " FROM files WHERE id = %s AND owner = %s AND kind IS NULL",
            (
                name,
                owner,
                encrypt(settings(request).encryption_key, key),
                body["endpoint"],
                window,
                Jsonb(metadata) if metadata is not None else None,
                of_a_service,
                WINDOWS[window],
                str(body.get("input_file_id")).replace("\0", ""),
                owner,
            ),
        )
    if not cursor.rowcount:
        raise HTTPException(400, "`input_file_id` is not one of your files with `purpose` `batch`.")
    return JSONResponse(batch_object(await find_batch(request, name, owner)))


async def get_batch(request: Request) -> Response:
    _, owner = await authenticate(request)
    return JSONResponse(batch_object(await find_batch(request, request.path_params["id"], owner)))


async def list_batches(request: Request) -> Response:
    _, owner = await authenticate(request)
    limit = request.query_params.get("limit", "20")
    if not limit.isdigit() or not 1 <= int(limit) <= 100:  # noqa: PLR2004
        raise HTTPException(400, "`limit` must be from 1 to 100.")
    where, values = "WHERE b.owner = %s", [owner]
    if after := request.query_params.get("after"):
        where += " AND (b.created_at, b.id) < (SELECT created_at, id FROM batches WHERE id = %s)"
        values.append(after.replace("\0", ""))
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            f"{BATCH} {where} GROUP BY b.id ORDER BY b.created_at DESC, b.id DESC LIMIT %s",
            (*values, int(limit) + 1),
        )
        rows = await cursor.fetchall()
    data = [batch_object(row) for row in rows[: int(limit)]]
    ends = {"first_id": data[0]["id"], "last_id": data[-1]["id"]} if data else {}
    return JSONResponse(
        {"object": "list", "data": data, "has_more": len(rows) > int(limit), **ends}
    )


async def cancel_batch(request: Request) -> Response:
    """The worker ends it, when the engine answers what it had already received."""
    _, owner = await authenticate(request)
    name = request.path_params["id"]
    await find_batch(request, name, owner)
    async with pool(request).connection() as connection:
        cursor = await connection.execute(
            "UPDATE batches SET status = 'cancelling',"
            " cancelling_at = coalesce(cancelling_at, now())"
            " WHERE id = %s AND ended_at IS NULL",
            (name,),
        )
    if not cursor.rowcount:
        raise HTTPException(409, "The batch has already ended.")
    return JSONResponse(batch_object(await find_batch(request, name, owner)))


async def delete_batch(request: Request) -> Response:
    """With its requests, its answers and what it made. OpenAI does not have it."""
    _, owner = await authenticate(request)
    name = request.path_params["id"]
    await find_batch(request, name, owner)
    async with pool(request).connection() as connection, connection.transaction():
        cursor = await connection.execute("SELECT id FROM files WHERE batch_id = %s", (name,))
        files = [row["id"] for row in await cursor.fetchall()]
        cursor = await connection.execute(
            "DELETE FROM batches WHERE id = %s AND ended_at IS NOT NULL", (name,)
        )
    if not cursor.rowcount:
        raise HTTPException(409, "The batch has not ended. Cancel it first.")
    for file in files:
        (media.DIRECTORY / file).unlink(missing_ok=True)
    return JSONResponse({"id": name, "object": "batch", "deleted": True})


async def replace_key(request: Request) -> Response:
    """The batches of a person go on with another key: an application has renewed the one that
    created them. Only for the other services.
    """
    secret = settings(request).gateway_key
    if not secrets.compare_digest(
        request.headers.get("Authorization", "").encode(), f"Bearer {secret}".encode()
    ):
        raise HTTPException(401, "It is only for the platform.")
    body = await request.json()
    cipher = settings(request).encryption_key
    async with pool(request).connection() as connection, connection.transaction():
        cursor = await connection.execute(
            "SELECT id, key FROM batches WHERE owner = %s AND key IS NOT NULL FOR UPDATE",
            (f"person:{body['person']}",),
        )
        for row in await cursor.fetchall():
            key = decrypt(cipher, bytes(row["key"]))
            if hashlib.sha256(key.encode()).hexdigest() in body["previous"]:
                await connection.execute(
                    "UPDATE batches SET key = %s WHERE id = %s",
                    (encrypt(cipher, body["key"]), row["id"]),
                )
    return Response(status_code=204)


async def show_error(_request: Request, problem: Exception) -> Response:
    """The errors of the API of OpenAI."""
    assert isinstance(problem, HTTPException)  # noqa: S101
    kind = "invalid_request_error" if problem.status_code < 500 else "server_error"  # noqa: PLR2004
    body = {"message": problem.detail, "type": kind, "param": None, "code": None}
    return JSONResponse({"error": body}, problem.status_code)


async def waiting(database: Pool) -> list[dict[str, Any]]:
    async with database.connection() as connection:
        cursor = await connection.execute(
            "SELECT b.model, count(*) AS requests"
            " FROM requests r JOIN batches b ON b.id = r.batch_id"
            " WHERE r.ok IS NULL AND b.ended_at IS NULL AND b.model IS NOT NULL GROUP BY b.model"
        )
        return await cursor.fetchall()


async def metrics(request: Request) -> Response:
    text = "# TYPE nano_batch_requests_waiting gauge\n"
    for row in await waiting(pool(request)):
        text += line("nano_batch_requests_waiting", row["requests"], model=row["model"])
    return PlainTextResponse(text + (Worker.current.metrics() if Worker.current else ""))


Endpoint = Callable[[Request], Awaitable[Response]]


def route(path: str, method: str, endpoint: Endpoint) -> Route:
    return Route(path, endpoint, methods=[method])


ROUTES = [
    route("/internal/metrics", "GET", metrics),
    route("/internal/keys", "PUT", replace_key),
    route("/v1/files", "POST", create_file),
    route("/v1/files", "GET", list_files),
    route("/v1/files/{id}", "GET", get_file),
    route("/v1/files/{id}", "DELETE", delete_file),
    route("/v1/files/{id}/content", "GET", download_file),
    route("/v1/batches", "POST", create_batch),
    route("/v1/batches", "GET", list_batches),
    route("/v1/batches/{id}", "GET", get_batch),
    route("/v1/batches/{id}", "DELETE", delete_batch),
    route("/v1/batches/{id}/cancel", "POST", cancel_batch),
]
