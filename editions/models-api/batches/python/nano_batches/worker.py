"""The worker of the batches: it sends their requests to the gateway, as one more application.

What is running is only in its memory. In the database a request is either pending or done,
so after a restart it only has to go on with the pending ones.
"""

import asyncio
import contextlib
import json
import logging
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx2
from nano import hold
from nano.crypto import decrypt
from nano.database import Pool
from nano.metrics import line

from nano_batches import media
from nano_batches.batch_file import Request, error, parse
from nano_batches.settings import Settings

log = logging.getLogger("nano.batch")

IDLE = 1.0  # seconds between two looks at the database
BUFFER = 50  # requests of each batch in memory
MAX_WAIT = 300  # seconds between two attempts
# After these attempts, a request that fails while others succeed is the problem.
PATIENCE = 8
UNAUTHORIZED, TIMEOUT, BUDGET, BUSY = 401, 408, 422, 429
# With the machines away, or only the ones that the project can use.
PAUSED = (503, 403)
# Requests of batches at the same time, for each model: the first ones, and the most.
START, MOST = 4, 256
LOOK = 5  # seconds between two looks at the queues of the engines, or at a long work
LOST = 600  # seconds without news of a long work, until it starts again
MISSING = 404
PAUSED_WAIT = 10  # seconds, while no machine can serve the model
Row = dict[str, Any]


@dataclass
class Batch:
    """A batch that is running."""

    id: str
    model: str
    endpoint: str
    key: str
    of_a_service: bool = False
    waiting: deque[Row] = field(default_factory=deque)
    running: set[int] = field(default_factory=set)


def result_line(batch: Batch, row: Row, response: Row | None, problem: Row | None) -> str:
    """A line of the files with the results, in the format of OpenAI."""
    name = f"batch_req_{batch.id.removeprefix('batch_')}_{row['line']}"
    line = {"id": name, "custom_id": row["custom_id"], "response": response, "error": problem}
    # PostgreSQL does not store this character, and JSON escapes it.
    return json.dumps(line)


class Worker:
    # The one of this process, for its metrics.
    current: "Worker | None" = None

    def __init__(self, settings: Settings, pool: Pool, gateway: httpx2.AsyncClient) -> None:
        self.settings = settings
        self.pool = pool
        self.gateway = gateway
        self.batches: dict[str, Batch] = {}
        self.running: Counter[str] = Counter()
        self.tasks: set[asyncio.Task[None]] = set()
        self.last_success: dict[str, float] = {}
        self.active: set[str] = set()
        self.wake = asyncio.Event()
        self.hours = hold.parse(settings.batch_pause_hours)
        self.zone = ZoneInfo(settings.timezone)
        self.holidays = hold.dates(settings.holidays)
        self.busy: set[str] = set()  # they wait
        self.queued: set[str] = set()  # there was a queue in the last look
        self.limits: dict[str, int] = {}
        # The models that have used all their limit since the last look, and the ones whose engine
        # has already been full.
        self.used: set[str] = set()
        self.filled: set[str] = set()
        # Files that are on the disk, and not yet in the database.
        self.writing: set[str] = set()
        self.looked = -float(LOOK)

    def slots(self, model: str) -> int:
        """How many requests to this model can be running now: the only place that decides it."""
        if model in self.busy or hold.within(self.hours, datetime.now(self.zone), self.holidays):
            return 0
        return self.limits.get(model, START)

    async def look(self) -> None:
        """Which models have a queue. Without the metrics, none."""
        if not self.active or time.monotonic() - self.looked < LOOK:
            return
        self.looked = time.monotonic()
        queues: dict[str, float] = {}
        deployments: list[Row] = []
        try:
            authorization = {"Authorization": f"Bearer {self.settings.gateway_key}"}
            models = await self.gateway.get("/model/info", headers=authorization, timeout=LOOK)
            deployments = models.raise_for_status().json()["data"]
            url = f"{self.settings.metrics_url}/api/v1/query"
            answer = await self.gateway.get(url, params={"query": hold.QUEUES}, timeout=LOOK)
            queues = {
                item["metric"].get("instance", ""): float(item["value"][1])
                for item in answer.raise_for_status().json()["data"]["result"]
            }
        except (httpx2.HTTPError, ValueError, KeyError) as problem:
            log.warning("The queues of the engines are not known: %s", type(problem).__name__)
        engines = hold.engines(deployments)
        found = hold.busy(engines, queues)
        measured = {model for model, names in engines.items() if names <= queues.keys()}
        known = measured & hold.ordered(deployments)
        self.adapt(known, found, hold.most(deployments))
        # Where the people go first, half of the requests can be enough: they only wait if not.
        busy = {model for model in found if model not in known or model in self.queued}
        for model in busy ^ self.busy:
            log.info("The batches of %s %s", model, "wait" if model in busy else "go on")
        self.busy, self.queued = busy, found

    def metrics(self) -> str:
        """The requests of each model that are running, and how many could be: 0 while they wait."""
        text = "# TYPE nano_batch_requests_running gauge\n"
        text += "# TYPE nano_batch_requests_allowed gauge\n"
        for model in sorted({batch.model for batch in self.batches.values()}):
            text += line("nano_batch_requests_running", self.running[model], model=model)
            text += line("nano_batch_requests_allowed", self.slots(model), model=model)
        return text

    def adapt(self, known: set[str], found: set[str], most: dict[str, int]) -> None:
        """Look for how many requests the engine of each model can take: more while they are all
        running and it has no queue, and half when it has one. After the first queue, little by
        little. Without knowing it, a few, or half of the ones that the administrator allows.
        """
        for model in {batch.model for batch in self.batches.values()}:
            limit = self.limits.get(model, START)
            if model not in known:
                limit = max(most[model] // 2, 1) if model in most else START
                self.filled.discard(model)
            elif model in found - self.queued:
                limit = max(limit // 2, START)
                self.filled.add(model)
            elif model not in found and model in self.used:
                limit += START if model in self.filled else limit
            self.limits[model] = min(limit, most.get(model, MOST))
        self.used.clear()

    async def execute(self, query: str, values: tuple[Any, ...] = ()) -> list[Row]:
        async with self.pool.connection() as connection:
            cursor = await connection.execute(query.encode(), values)
            return await cursor.fetchall() if cursor.description else []

    async def run(self) -> None:
        try:
            await self.go_on()
        finally:
            for task in self.tasks:
                task.cancel()
            await asyncio.gather(*self.tasks, return_exceptions=True)

    async def go_on(self) -> None:
        cleaned = 0.0
        while True:
            self.wake.clear()
            try:
                if time.monotonic() - cleaned > 3600 or not cleaned:  # noqa: PLR2004
                    await self.clean()
                    cleaned = time.monotonic()
                await self.validate()
                await self.refresh()
                await self.finish()
                await self.look()
                await self.send_waiting()
            except Exception as problem:
                # Without the message, which can have content.
                log.error("The worker failed: %s", type(problem).__name__)
                await asyncio.sleep(IDLE)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(), IDLE)

    async def validate(self) -> None:
        """Turn the file of each new batch into its requests."""
        rows = await self.execute(
            "SELECT b.id, b.endpoint, f.content FROM batches b"
            " LEFT JOIN files f ON f.id = b.input_file_id"
            " WHERE b.status = 'validating' ORDER BY b.created_at LIMIT 1"
        )
        for row in rows:
            if row["content"] is None:
                requests: list[Request] = []
                errors = [error("missing_file", "The file was deleted.")]
            else:
                limit = self.settings.max_requests
                requests, errors = await asyncio.to_thread(
                    parse, bytes(row["content"]), row["endpoint"], limit
                )
            if errors:
                await self.end(row["id"], "failed", errors)
                continue
            async with self.pool.connection() as connection, connection.transaction():
                cursor = await connection.execute(
                    "UPDATE batches SET status = 'in_progress', started_at = now(), model = %s,"
                    " total = %s WHERE id = %s AND status = 'validating'",
                    (requests[0].model, len(requests), row["id"]),
                )
                if not cursor.rowcount:  # it has just been cancelled
                    continue
                copy = "COPY requests (batch_id, line, custom_id, body) FROM STDIN"
                async with connection.cursor().copy(copy) as rows_in:
                    for item in requests:
                        await rows_in.write_row((row["id"], item.line, item.custom_id, item.body))
            log.info("Batch %s: %d requests", row["id"], len(requests))
            self.wake.set()

    async def refresh(self) -> None:
        """The batches that can send requests now."""
        rows = await self.execute(
            "SELECT id, model, endpoint, key, of_a_service FROM batches"
            " WHERE status = 'in_progress' AND expires_at > now()"
            " AND (paused_until IS NULL OR paused_until <= now())"
            " ORDER BY created_at"
        )
        found = {row["id"] for row in rows}
        for name in [name for name in self.batches if name not in found]:
            if self.batches[name].running:
                self.batches[name].waiting.clear()
            else:
                del self.batches[name]
        for row in rows:
            if row["id"] not in self.batches:
                key = decrypt(self.settings.encryption_key, bytes(row["key"]))
                self.batches[row["id"]] = Batch(
                    row["id"], row["model"], row["endpoint"], key, row["of_a_service"]
                )
        self.active = found

    async def finish(self) -> None:
        """End the batches that are complete, cancelled or out of time."""
        rows = await self.execute(
            "SELECT id, status, expires_at <= now() AS late, NOT EXISTS"
            " (SELECT FROM requests WHERE batch_id = batches.id AND ok IS NULL) AS complete"
            " FROM batches WHERE status IN ('in_progress', 'cancelling')"
        )
        for row in rows:
            batch = self.batches.get(row["id"])
            if batch and batch.running:
                continue
            if row["status"] == "cancelling":
                await self.end(row["id"], "cancelled")
            elif row["complete"]:
                await self.end(row["id"], "completed")
            elif row["late"]:
                await self.end(row["id"], "expired")

    async def end(self, name: str, status: str, errors: list[Row] | None = None) -> None:
        """What was not done goes to the file of errors, as OpenAI does."""
        reason = {"expired": "The deadline of the batch arrived before this request.",
                  "cancelled": "The batch was cancelled before this request."}.get(
            status, "The batch ended before this request.")  # fmt: skip
        problem = json.dumps({"code": f"batch_{status}", "message": reason})
        async with self.pool.connection() as connection, connection.transaction():
            await connection.execute(
                "UPDATE requests SET ok = false, result = json_build_object("
                "'id', 'batch_req_' || substr(batch_id, 7) || '_' || line,"
                " 'custom_id', custom_id, 'response', NULL, 'error', %s::json)::text"
                " WHERE batch_id = %s AND ok IS NULL",
                (problem, name),
            )
            await connection.execute(
                "UPDATE batches SET status = %s, errors = %s, ended_at = now(), key = NULL,"
                " paused_until = NULL WHERE id = %s",
                (status, json.dumps(errors) if errors else None, name),
            )
        self.batches.pop(name, None)
        log.info("Batch %s: %s", name, status)

    async def refill(self, batch: Batch) -> None:
        batch.waiting.extend(
            await self.execute(
                "SELECT line, custom_id, body, attempts, job FROM requests WHERE batch_id = %s"
                " AND ok IS NULL AND next_at <= now() AND line <> ALL(%s) ORDER BY line LIMIT %s",
                (batch.id, list(batch.running), BUFFER),
            )
        )

    async def send_waiting(self) -> None:
        """Fill the slots of each model, taking one request of each batch in turns."""
        for model in {batch.model for batch in self.batches.values()}:
            turns = deque(
                batch
                for name, batch in self.batches.items()
                if batch.model == model and name in self.active
            )
            while turns and self.running[model] < self.slots(model):
                batch = turns.popleft()
                if not batch.waiting:
                    await self.refill(batch)
                if not batch.waiting:
                    continue
                row = batch.waiting.popleft()
                batch.running.add(row["line"])
                self.running[model] += 1
                task = asyncio.create_task(self.process(batch, row))
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)
                turns.append(batch)
            if self.running[model] >= self.limits.get(model, START):
                self.used.add(model)
            # The next time, another batch goes first.
            if turns:
                first = turns[0].id
                names = list(self.batches)
                start = names.index(first)
                self.batches = {n: self.batches[n] for n in names[start:] + names[:start]}

    async def process(self, batch: Batch, row: Row) -> None:
        try:
            await self.send(batch, row)
        except Exception as problem:
            log.error("Batch %s, line %d: %s", batch.id, row["line"], type(problem).__name__)
            await asyncio.sleep(IDLE)
        finally:
            batch.running.discard(row["line"])
            self.running[batch.model] -= 1
            self.wake.set()

    async def send(self, batch: Batch, row: Row) -> None:
        if batch.endpoint in media.MAKERS and media.is_full():
            log.warning("There is no room for more files on the disk")
            await self.hold(batch, PAUSED_WAIT, "disk_full")
            return
        key = batch.key
        request = json.loads(row["body"])
        try:
            answer = await self.ask(batch, row, request)
        except httpx2.TransportError:
            await self.retry(batch, row)
            return
        status = answer.status_code
        prefix = f"file-{batch.id.removeprefix('batch_')}-{row['line']}"
        content, made = media.read(batch.endpoint, prefix, request, answer)
        kind = content.get("error") if isinstance(content, dict) else None
        kind = kind.get("type") if isinstance(kind, dict) else None

        if status == BUDGET and kind == "budget_exceeded":
            await self.hold(batch, self.settings.budget_wait, "budget_exceeded")
        elif status in PAUSED and "Model is blocked" in answer.text:
            await self.hold(batch, PAUSED_WAIT, "model_paused")
        elif status == UNAUTHORIZED and await self.renew(batch) != key:
            await self.retry(batch, row)
        elif status == UNAUTHORIZED and await self.is_revoked(key):
            await self.stop(batch, row)
        elif status in {UNAUTHORIZED, TIMEOUT, BUSY} or answer.is_server_error:
            alive = time.monotonic() - self.last_success.get(batch.model, -MAX_WAIT) < MAX_WAIT
            if answer.is_server_error and row["attempts"] >= PATIENCE and alive:
                await self.store(batch, row, answer, content)
            else:
                await self.retry(batch, row)
        else:
            if answer.is_success:
                self.last_success[batch.model] = time.monotonic()
            await self.store(batch, row, answer, content, made)

    async def inputs(self, batch: Batch, names: set[str]) -> dict[str, media.File]:
        """The files of a request, only if they are of the person of the batch."""
        rows = await self.execute(
            "SELECT f.id, f.filename, f.kind FROM files f JOIN batches b ON b.owner = f.owner"
            " WHERE b.id = %s AND f.id = ANY(%s) AND f.kind IS NOT NULL",
            (batch.id, list(names)),
        )
        found = {}
        for row in rows:
            path = media.DIRECTORY / row["id"]
            if path.exists():
                content = await asyncio.to_thread(path.read_bytes)
                found[row["id"]] = media.File(row["id"], row["filename"], row["kind"], content)
        return found

    def headers(self, batch: Batch) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {batch.key}",
            "x-nano-batch": self.settings.batch_token,
            # As the entry point does: the budget of the chat is not for the keys.
            "x-litellm-customer-id": "api",
            **({"x-nano-service": self.settings.service_token} if batch.of_a_service else {}),
        }

    async def renew(self, batch: Batch) -> str:
        """The key of the batch now: its application may have asked for another one."""
        for row in await self.execute(
            "SELECT key FROM batches WHERE id = %s AND key IS NOT NULL", (batch.id,)
        ):
            batch.key = decrypt(self.settings.encryption_key, bytes(row["key"]))
        return batch.key

    async def ask(self, batch: Batch, row: Row, request: Row) -> httpx2.Response:
        if row["job"]:
            return await self.wait(batch, row)
        names = set[str]()
        if batch.endpoint in media.ENDPOINTS:
            names = {name for names in media.references(request).values() for name in names}
        files = await self.inputs(batch, names) if names else {}
        if missing := names - files.keys():
            problem = {
                "message": f"There is no file {min(missing)}",
                "type": "invalid_request_error",
            }
            return httpx2.Response(MISSING, json={"error": problem})
        body = {**media.prepare(batch.endpoint, request), "service_tier": "batch"}
        options = media.content_of(body, files)
        answer = await self.gateway.post(batch.endpoint, headers=self.headers(batch), **options)
        if batch.endpoint != media.VIDEOS or not answer.is_success:
            return answer
        row["job"] = answer.json()["id"]
        await self.save_job(batch, row)
        return await self.wait(batch, row)

    async def save_job(self, batch: Batch, row: Row) -> None:
        await self.execute(
            "UPDATE requests SET job = %s WHERE batch_id = %s AND line = %s",
            (row["job"], batch.id, row["line"]),
        )

    async def wait(self, batch: Batch, row: Row) -> httpx2.Response:
        """Until the engine has made it. Also after a restart of the platform."""
        path = f"{batch.endpoint}/{row['job']}"
        seen = time.monotonic()
        while True:
            answer, key = None, batch.key
            with contextlib.suppress(httpx2.TransportError):
                answer = await self.gateway.get(path, headers=self.headers(batch))
            if answer is not None and answer.status_code == UNAUTHORIZED:
                # The engine goes on with it, so it is not asked for again.
                if await self.renew(batch) != key:
                    continue
                if await self.is_revoked(key):
                    return answer
            if answer is not None and answer.is_success:
                seen = time.monotonic()
                state = answer.json()
                if state["status"] == "completed":
                    return await self.gateway.get(f"{path}/content", headers=self.headers(batch))
                if state["status"] == "failed":
                    problem = state.get("error") or {"message": "The engine could not make it."}
                    return httpx2.Response(422, json={"error": problem})
            elif time.monotonic() - seen > LOST or (
                answer is not None and answer.status_code == MISSING
            ):
                # The engine has started again, and does not know it.
                row["job"] = None
                await self.save_job(batch, row)
                return httpx2.Response(503, json={"error": {"message": "The engine lost it."}})
            await asyncio.sleep(LOOK)

    async def hold(self, batch: Batch, seconds: int, reason: str) -> None:
        """The batch sends nothing for a while, and its requests stay pending."""
        await self.execute(
            "UPDATE batches SET paused_until = now() + make_interval(secs => %s), paused_for = %s"
            " WHERE id = %s",
            (seconds, reason, batch.id),
        )
        batch.waiting.clear()
        self.active.discard(batch.id)

    async def store(
        self,
        batch: Batch,
        row: Row,
        answer: httpx2.Response,
        content: Any,
        files: list[media.File] | None = None,
    ) -> None:
        request_id = answer.headers.get("x-litellm-call-id", "")
        response = {"status_code": answer.status_code, "request_id": request_id, "body": content}
        names = {file.id for file in files or []}
        self.writing |= names
        try:
            for file in files or []:
                path = media.DIRECTORY / file.id
                await asyncio.to_thread(path.write_bytes, file.content)
            async with self.pool.connection() as connection, connection.transaction():
                cursor = await connection.execute(
                    "UPDATE requests SET ok = %s, result = %s"
                    " WHERE batch_id = %s AND line = %s AND ok IS NULL",
                    (
                        answer.is_success,
                        result_line(batch, row, response, None),
                        batch.id,
                        row["line"],
                    ),
                )
                # It goes on. Until a request ends, the reason of the last pause is still true.
                await connection.execute(
                    "UPDATE batches SET paused_for = NULL"
                    " WHERE id = %s AND paused_for IS NOT NULL AND paused_until <= now()",
                    (batch.id,),
                )
                for file in files if files and cursor.rowcount else []:
                    await connection.execute(
                        "INSERT INTO files (id, owner, filename, batch_id, kind, size)"
                        " SELECT %s, owner, %s, id, %s, %s FROM batches WHERE id = %s",
                        (file.id, file.name, file.kind, len(file.content), batch.id),
                    )
        finally:
            self.writing -= names

    async def retry(self, batch: Batch, row: Row) -> None:
        wait = min(2 ** min(row["attempts"], 10), MAX_WAIT)
        await self.execute(
            "UPDATE requests SET attempts = attempts + 1,"
            " next_at = now() + make_interval(secs => %s) WHERE batch_id = %s AND line = %s",
            (wait, batch.id, row["line"]),
        )

    async def is_revoked(self, key: str) -> bool:
        """The engine can also answer 401, if its own key is wrong."""
        answer = await self.gateway.get("/key/info", headers={"Authorization": f"Bearer {key}"})
        return answer.status_code == UNAUTHORIZED

    async def stop(self, batch: Batch, row: Row) -> None:
        """The key no longer works. It ends when its other requests do."""
        batch.waiting.clear()
        self.active.discard(batch.id)
        # Before anything else: if all of them are rejected at once, the last one ends it.
        batch.running.discard(row["line"])
        if batch.running:
            await self.execute(
                "UPDATE batches SET paused_until = now() + interval '5 seconds' WHERE id = %s",
                (batch.id,),
            )
            return
        message = "The key that created the batch is no longer valid."
        await self.end(batch.id, "failed", [error("invalid_key", message)])

    async def clean(self) -> None:
        """Delete what has expired, with its content."""
        days = self.settings.retention_days
        await self.execute(
            "DELETE FROM batches WHERE ended_at < now() - make_interval(days => %s)", (days,)
        )
        await self.execute(
            "DELETE FROM files WHERE batch_id IS NULL AND created_at < now()"
            " - make_interval(days => %s + CASE WHEN kind IS NULL THEN 0 ELSE %s END)"
            " AND id NOT IN (SELECT input_file_id FROM batches WHERE status = 'validating')",
            (days, media.KEEP),
        )
        found = {path.name for path in media.DIRECTORY.iterdir()} - self.writing
        kept = {
            row["id"] for row in await self.execute("SELECT id FROM files WHERE kind IS NOT NULL")
        }
        for name in found - kept:
            (media.DIRECTORY / name).unlink(missing_ok=True)


async def work(settings: Settings, pool: Pool) -> None:
    # The gateway has its own limit, that is long for a batch.
    options: Row = {
        "timeout": httpx2.Timeout(None, connect=60),
        # How many there are is decided for each model.
        "limits": httpx2.Limits(max_connections=None),
    }
    async with httpx2.AsyncClient(base_url=settings.gateway_url, **options) as gateway:
        Worker.current = Worker(settings, pool, gateway)
        await Worker.current.run()
