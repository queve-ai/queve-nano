import json
import secrets
import time
from collections.abc import Iterator
from typing import Any

import httpx2
import pytest

from .browser import Chat
from .conftest import MODEL, Stack, chat


@pytest.fixture(scope="module")
def prometheus(stack: Stack) -> Iterator[httpx2.Client]:
    with httpx2.Client(base_url=stack.url("prometheus", 9090), timeout=30) as client:
        yield client


def query(prometheus: httpx2.Client, expression: str) -> list[dict[str, Any]]:
    answer = prometheus.get("/api/v1/query", params={"query": expression})
    result: list[dict[str, Any]] = answer.raise_for_status().json()["data"]["result"]
    return result


def wait_for_series(prometheus: httpx2.Client, expression: str) -> list[dict[str, Any]]:
    deadline = time.monotonic() + 45
    while not (result := query(prometheus, expression)) and time.monotonic() < deadline:
        time.sleep(1)
    return result


def test_the_gateway_and_the_engine_are_measured(prometheus: httpx2.Client) -> None:
    assert wait_for_series(prometheus, 'up{job="litellm"} == 1')
    assert wait_for_series(prometheus, 'up{job="engines"} == 1')
    for job in ("batches", "nodes-state", "machine"):
        assert wait_for_series(prometheus, f'up{{job="{job}"}} == 1'), job


def test_a_request_is_measured_without_its_content(
    public: httpx2.Client, admin: httpx2.Client, prometheus: httpx2.Client
) -> None:
    text = secrets.token_hex(8)
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    # The first request creates the series, and the second one is a change in them.
    assert chat(public, key, text).status_code == 200
    names = (
        "litellm_proxy_total_requests_metric_total",
        "litellm_total_tokens_metric_total",
        "litellm_request_total_latency_metric_count",
    )
    selector = f'{{requested_model="{MODEL}"}}'
    before = {}
    for name in names:
        assert wait_for_series(prometheus, name + selector), name
        before[name] = float(query(prometheus, f"sum({name}{selector})")[0]["value"][1])
    assert chat(public, key, text).status_code == 200
    for name in names:
        assert wait_for_series(prometheus, f"sum({name}{selector}) > {before[name]}"), name
    assert text not in json.dumps(query(prometheus, '{job="litellm"}'))
    assert wait_for_series(prometheus, "llamacpp:prompt_tokens_total > 0")


def test_people_are_not_in_the_metrics(stack: Stack, admin: httpx2.Client) -> None:
    text = secrets.token_hex(8)
    person = Chat(stack, "alice")
    assert person.send(text)["type"] == "text"
    person.http.close()

    metrics = admin.get("/metrics/").raise_for_status().text
    assert "litellm_proxy_total_requests_metric_total{" in metrics
    assert "alice" not in metrics
    assert person.user["openidId"] not in metrics
    assert text not in metrics


def test_the_metrics_are_private(public: httpx2.Client, stack: Stack) -> None:
    for path in ("/metrics", "/metrics/", "/v1/metrics"):
        assert "litellm_" not in public.get(path).text
        assert httpx2.get(stack.url("caddy", 80) + path).status_code == 404
