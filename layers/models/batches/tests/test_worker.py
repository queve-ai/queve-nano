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


@pytest.fixture(autouse=True)
def options(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DATABASE_URL", "LITELLM_MASTER_KEY", "NANO_CLIENT_SECRET", "BASE_URL"):
        monkeypatch.setenv(name, "x")
    for name in ("NANO_ENCRYPTION_KEY", "NANO_BATCH_TOKEN"):
        monkeypatch.setenv(name, "x")


def test_a_batch_ends_if_all_its_requests_are_rejected_at_once() -> None:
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


def limits(
    capacity: int, looks: int, *, provider: str = "hosted_vllm", most: int = 0, metrics: bool = True
) -> list[int]:
    """The requests of a long batch after each look at an engine that can take so many."""
    parameters = {"model": f"{provider}/a", "api_base": "http://engine:8000/v1"}
    parameters |= {"max_parallel_requests": most} if most else {}
    models = {"data": [{"model_name": "a", "litellm_params": parameters, "model_info": {}}]}

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/model/info":
            return httpx2.Response(200, json=models)
        queue = max(0, worker.running["a"] - capacity)
        found = [{"metric": {"instance": "engine:8000"}, "value": [0, str(queue)]}]
        return httpx2.Response(200, json={"data": {"result": found if metrics else []}})

    async def run() -> list[int]:
        seen = []
        for _ in range(looks):
            worker.running["a"] = worker.slots("a") or capacity
            worker.looked = -1000
            await worker.look()
            seen.append(worker.limits["a"])
        return seen

    transport = httpx2.MockTransport(answer)
    gateway = httpx2.AsyncClient(transport=transport, base_url="http://gateway")
    worker = NoDatabase(Settings(), cast(Pool, None), gateway)
    worker.batches = {"batch_a": Batch("batch_a", "a", "/v1/chat/completions", "sk-a")}
    worker.active = {"batch_a"}
    return asyncio.run(run())


def test_each_model_finds_how_many_requests_its_engine_can_take() -> None:
    seen = limits(capacity=50, looks=60)
    assert seen[:4] == [8, 16, 32, 64]
    # After the first queue it goes back, and looks for the limit little by little.
    assert seen[4] == 32
    assert all(24 <= limit <= 56 for limit in seen[4:])
    # A small one stays small.
    assert max(limits(capacity=6, looks=20)) == 8


def test_the_limit_of_a_model_is_also_for_its_batches() -> None:
    assert limits(capacity=500, looks=20, most=24)[-1] == 24
    assert limits(capacity=5000, looks=20)[-1] == 256


@pytest.mark.parametrize("engine", [{"provider": "openai"}, {"metrics": False}])
def test_without_priorities_or_without_metrics_it_does_not_grow(engine: dict[str, Any]) -> None:
    assert set(limits(capacity=50, looks=5, **engine)) == {4}
    # Half of what the engine takes is for the people.
    assert set(limits(capacity=50, looks=5, most=30, **engine)) == {15}
