"""The same tests for every engine, against a real one started with its recipe.

    ENGINE=vllm ENGINE_URL=http://192.0.2.10:8000 ENGINE_API_KEY=... \\
      uv run pytest tests/engines -s

They are run by hand, because continuous integration has no GPU. `REQUESTS`, for each class,
has to be larger than what the engine serves at the same time.
"""

import asyncio
import os
import statistics
import time

import httpx2
import openai
import pytest

if "ENGINE_URL" not in os.environ:
    pytest.skip("they need a real engine", allow_module_level=True)

ENGINE = os.environ["ENGINE"]
URL = os.environ["ENGINE_URL"]
KEY = os.environ["ENGINE_API_KEY"]
REQUESTS = int(os.environ.get("REQUESTS", "64"))
TOKENS = int(os.environ.get("TOKENS", "128"))
# What layers/models/litellm/service_classes.py sends. The interactive requests have no priority.
CLASSES = {"batch": {"priority": 20}, "flexible": {"priority": 10}, "interactive": {}}


def model() -> str:
    return openai.OpenAI(base_url=f"{URL}/v1", api_key=KEY).models.list().data[0].id


def test_answers() -> None:
    client = openai.OpenAI(base_url=f"{URL}/v1", api_key=KEY)
    answer = client.chat.completions.create(
        model=model(), messages=[{"role": "user", "content": "Hello"}], max_tokens=8
    )
    assert answer.choices[0].message.content
    assert answer.usage
    assert answer.usage.completion_tokens > 0


def test_needs_the_key() -> None:
    body = {"model": "any", "messages": [{"role": "user", "content": "Hello"}]}
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        answer = httpx2.post(f"{URL}/v1/chat/completions", json=body, headers=headers)
        assert answer.status_code == 401


def test_health_and_metrics() -> None:
    headers = {"Authorization": f"Bearer {KEY}"}
    assert httpx2.get(f"{URL}/health").status_code == 200
    assert "# TYPE" in httpx2.get(f"{URL}/metrics", headers=headers).text


async def measure() -> dict[str, list[float]]:
    """Seconds until the first word of each request, by class, with the engine full."""
    name = model()
    limits = httpx2.Limits(max_connections=None)
    http = httpx2.AsyncClient(limits=limits, timeout=1800)
    client = openai.AsyncOpenAI(base_url=f"{URL}/v1", api_key=KEY, http_client=http, max_retries=0)
    waits: dict[str, list[float]] = {kind: [] for kind in CLASSES}

    async def ask(kind: str, number: int) -> None:
        start = time.monotonic()
        stream = await client.chat.completions.create(
            model=name,
            messages=[{"role": "user", "content": f"Tell me the story number {number}."}],
            max_tokens=TOKENS,
            stream=True,
            extra_body={**CLASSES[kind], "ignore_eos": True},
        )
        first = True
        async for chunk in stream:
            if first and chunk.choices and chunk.choices[0].delta.content:
                waits[kind].append(time.monotonic() - start)
                first = False

    async with http, asyncio.TaskGroup() as group:
        # The least urgent arrive first, and fill the engine.
        for kind in CLASSES:
            for number in range(REQUESTS):
                group.create_task(ask(kind, number))
            await asyncio.sleep(1)
    return waits


def test_the_most_urgent_go_first() -> None:
    waits = asyncio.run(measure())
    medians = {kind: statistics.median(values) for kind, values in waits.items()}
    for kind, values in waits.items():
        print(f"\n{kind}: median {medians[kind]:.1f} s, maximum {max(values):.1f} s", end="")
    assert all(len(values) == REQUESTS for values in waits.values())
    if ENGINE == "llama-cpp":
        # It has no priorities: in order of arrival. If this fails, it has them now, and the
        # guide has to change.
        assert medians["batch"] < medians["flexible"] < medians["interactive"]
    else:
        assert medians["interactive"] < medians["flexible"] < medians["batch"]
