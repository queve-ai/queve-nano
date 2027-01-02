import subprocess
import time
import uuid
from typing import Any

import httpx2
import pytest

from .conftest import MODEL, Stack, chat


@pytest.fixture
def key(admin: httpx2.Client) -> dict[str, Any]:
    response = admin.post("/key/generate", json={"user_id": f"user-{uuid.uuid4()}"})
    response.raise_for_status()
    created: dict[str, Any] = response.json()
    return created


def test_a_key_is_needed(public: httpx2.Client) -> None:
    assert public.get("/api/openai/v1/models").status_code == 401
    assert chat(public, "sk-wrong", "Hello").status_code == 401


def test_completion(public: httpx2.Client, key: dict[str, Any]) -> None:
    response = chat(public, key["key"], "Say hello")
    assert response.status_code == 200, response.text
    assert response.json()["choices"][0]["message"]["content"]


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/ui/",
        "/key/info",
        "/user/list",
        "/health/readiness",
        "/v1/model/info",
        "/v1/files/../../key/info",
        "/v1/memory",
        "/v1/litellm-chat/conversations",
        "/v1/../key/info",
        "//key/info",
    ],
)
def test_only_the_use_of_models_is_public(
    public: httpx2.Client, admin: httpx2.Client, path: str
) -> None:
    response = public.get(path, headers={"Authorization": admin.headers["Authorization"]})
    # The chat answers with its page to any address that it does not know.
    assert response.status_code == 404 or "<title>LibreChat</title>" in response.text


def test_the_addresses_say_what_is_of_openai(public: httpx2.Client, key: dict[str, Any]) -> None:
    headers = {"Authorization": f"Bearer {key['key']}"}

    def ask(path: str) -> int:
        return public.get(path, headers=headers).status_code

    names = public.get("/api/openai/v1/models", headers=headers).json()["data"]
    about = public.get("/api/queve/v1/models", headers=headers).json()["data"]
    assert {model["id"] for model in names} == {model["id"] for model in about}
    assert ask("/api/queve/v1/key") == 200
    assert ask("/api/openai/v1/batches?limit=1") == 200
    for path in (
        "/api/openai/v1/rerank", "/api/openai/v1/key", "/api/queve/v1/chat/completions",
        "/api/openai/key/list", "/api/openai/v1/../../key/list", "/api/queve/v1/team/list",
        "/api/openai",
        "/api/queve/",
    ):  # fmt: skip
        assert ask(path) == 404, path


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/openai/v1/responses", {"input": "Hello"}),
        (
            "/api/anthropic/v1/messages",
            {"max_tokens": 50, "messages": [{"role": "user", "content": "Hello"}]},
        ),
    ],
)
def test_the_agents_that_write_code(
    public: httpx2.Client, admin: httpx2.Client, path: str, body: dict[str, Any]
) -> None:
    """They do not speak the chat of OpenAI. The same models, keys and limits."""
    key = admin.post("/key/generate", json={"max_budget": 1}).raise_for_status().json()["key"]
    for headers in ({"Authorization": f"Bearer {key}"}, {"x-api-key": key}):
        answer = public.post(path, json={"model": MODEL, **body}, headers=headers)
        assert answer.status_code == 200, answer.text
        assert "output" in answer.json() or answer.json()["type"] == "message"
    headers = {"Authorization": f"Bearer {key}"}
    assert public.get("/api/openai/v1/responses/resp_1", headers=headers).status_code == 404
    assert public.get(path, headers=headers).status_code == 404
    assert public.post(path, json={"model": MODEL, **body}).status_code == 401
    chats = {"metadata": {"types": ["embedding"]}}
    other = admin.post("/key/generate", json=chats).raise_for_status().json()["key"]
    headers = {"Authorization": f"Bearer {other}"}
    answer = public.post(path, json={"model": MODEL, **body}, headers=headers)
    assert answer.status_code == 403, answer.text
    spent = {"max_budget": 1e-12, "spend": 1}
    other = admin.post("/key/generate", json=spent).raise_for_status().json()["key"]
    answer = public.post(
        path, json={"model": MODEL, **body}, headers={"Authorization": f"Bearer {other}"}
    )
    assert answer.status_code == 422, answer.text


def test_the_start_page(public: httpx2.Client) -> None:
    """It says what the edition has. The rest is in the browser, with the API."""
    answer = public.get("/start")
    assert answer.status_code == 200
    assert 'href="/portal"' in answer.text
    assert "{{" not in answer.text
    assert "connect-src 'self'" in answer.headers["Content-Security-Policy"]
    assert public.get("/start/es.json").json()["models"] == "Modelos"
    assert public.get("/help").headers["location"] == "/start"  # its address in 0.9


def test_usage_log_without_content(
    stack: Stack, public: httpx2.Client, admin: httpx2.Client, key: dict[str, Any]
) -> None:
    marker = f"marker{uuid.uuid4().hex}"
    assert chat(public, key["key"], f"Repeat this: {marker}").status_code == 200
    assert chat(public, key["key"], marker, model="missing").status_code >= 400
    # An error of the engine itself: the prompt does not fit in its context.
    assert chat(public, key["key"], f"{marker} " * 3000).status_code >= 400

    rows: list[dict[str, Any]] = []
    deadline = time.monotonic() + 45
    while not rows and time.monotonic() < deadline:
        time.sleep(1)
        logs = admin.get("/spend/logs", params={"user_id": key["user_id"], "summarize": "false"})
        rows = [row for row in logs.json() if float(row["spend"]) > 0]
    assert len(rows) == 1
    assert rows[0]["user"] == key["user_id"]
    assert rows[0]["model_group"] == MODEL
    assert rows[0]["model_id"]
    assert rows[0]["total_tokens"] > 0

    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "litellm", "litellm")
    assert key["user_id"] in dump
    assert marker not in dump
    stack.compose("exec", "-T", "redis", "redis-cli", "config", "set", "rdbcompression", "no")
    stack.compose("exec", "-T", "redis", "redis-cli", "save")
    assert marker not in stack.compose("exec", "-T", "redis", "sh", "-c", "strings /data/dump.rdb")
    assert marker not in stack.compose("logs")


@pytest.mark.parametrize("path", ["openai/v1/chat/completions", "anthropic/v1/messages"])
def test_a_request_that_is_too_large_does_not_reach_the_gateway(
    public: httpx2.Client, path: str
) -> None:
    """It reads all of it in memory, also if the key is not valid."""
    content = b'{"model": "' + b"x" * 51_000_000 + b'"}'
    headers = {"Authorization": "Bearer sk-not-a-key", "Content-Type": "application/json"}
    assert public.post(f"/api/{path}", headers=headers, content=content).status_code == 413


LEAVING = """
import http.client, os, signal, sys, threading, time
paths = ["/api/v1/openai/models", "/api/v1/models", "/api/v1/key"]
opened = [http.client.HTTPConnection("127.0.0.1", 4000, timeout=20) for _ in paths]
for connection in opened:
    connection.connect()
time.sleep(0.2)
os.kill(1, signal.SIGTERM)
time.sleep(0.4)
try:
    http.client.HTTPConnection("127.0.0.1", 4000, timeout=5).connect()
    print("it still takes connections")
except OSError:
    pass
def ask(connection, path):
    connection.request("GET", path, headers={"Authorization": "Bearer " + sys.argv[1]})
    print(path, connection.getresponse().status, flush=True)
asking = [threading.Thread(target=ask, args=each) for each in zip(opened, paths)]
for thread in asking:
    thread.start()
for thread in asking:
    thread.join()
"""


def test_what_had_arrived_is_answered_when_the_gateway_leaves(
    stack: Stack, public: httpx2.Client, key: dict[str, Any]
) -> None:
    """Some answers ask the gateway itself, which then takes no more connections."""
    try:
        said = stack.compose("exec", "-T", "litellm", "python", "-c", LEAVING, key["key"])
    except subprocess.CalledProcessError as error:  # the gateway ends, and this with it
        said = error.stdout
    finally:
        deadline = time.monotonic() + 120  # Docker starts it again
        while chat(public, key["key"], "Hello").status_code != 200:
            assert time.monotonic() < deadline
            time.sleep(1)
    assert sorted(said.splitlines()) == [
        "/api/v1/key 200", "/api/v1/models 200", "/api/v1/openai/models 200",
    ]  # fmt: skip
