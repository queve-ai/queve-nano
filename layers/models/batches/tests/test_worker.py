import asyncio
from typing import Any, cast

import httpx2
import pytest
from nano.database import Pool
from nano_batches.settings import Settings
from nano_batches.worker import Batch, Worker


class NoDatabase(Worker):
    """It writes down which batches end, instead of using PostgreSQL."""

    ended: list[str]

    async def execute(self, query: str, values: tuple[Any, ...] = ()) -> list[dict[str, Any]]:  # noqa: ARG002
        await asyncio.sleep(0)
        return []

    async def end(self, name: str, status: str, errors: Any = None) -> None:  # noqa: ARG002
        self.ended.append(f"{name} {status}")


def test_a_batch_ends_if_all_its_requests_are_rejected_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("DATABASE_URL", "LITELLM_MASTER_KEY", "NANO_CLIENT_SECRET", "BASE_URL"):
        monkeypatch.setenv(name, "x")
    for name in ("NANO_ENCRYPTION_KEY", "NANO_BATCH_TOKEN"):
        monkeypatch.setenv(name, "x")
    rejected = httpx2.MockTransport(lambda _: httpx2.Response(401, json={}))

    async def run() -> list[str]:
        async with httpx2.AsyncClient(transport=rejected, base_url="http://gateway") as gateway:
            worker = NoDatabase(Settings(), cast(Pool, None), gateway)
            worker.ended = []
            batch = Batch("batch_a", "a", "/v1/chat/completions", "sk-a")
            rows = [{"line": n, "custom_id": "a", "body": "{}", "attempts": 0, "job": None}
                    for n in range(4)]  # fmt: skip
            batch.running = {row["line"] for row in rows}
            await asyncio.gather(*(worker.process(batch, row) for row in rows))
            return worker.ended

    assert asyncio.run(run()) == ["batch_a failed"]
