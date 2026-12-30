"""The models of another platform. The other one is this same one, by its address for programs."""

import json
import subprocess
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest

from .conftest import Stack, chat
from .test_catalogue import Add, add, see  # noqa: F401
from .test_limits import create, first_rejection

OTHER = "http://caddy"
Connect = Callable[..., str]


@pytest.fixture
def connect(stack: Stack) -> Iterator[Connect]:
    def run(*args: str, key: str = "") -> str:
        command = ("exec", "-T", "litellm", "python3", "/etc/litellm/connect.py")
        return stack.compose(*command, *args, answers=f"{key}\n")

    yield run
    if "caddy" in run("status"):
        run("disconnect", OTHER)


def key_for(admin: httpx2.Client, *models: str, **options: Any) -> str:
    team = create(admin, "/team/new", models=list(models), **options)["team_id"]
    return str(create(admin, "/key/generate", team_id=team)["key"])


def test_connect(  # noqa: PLR0913, PLR0917
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, name: str, connect: Connect,
    add: Add,  # noqa: F811
) -> None:  # fmt: skip
    info = {"type": "chat", "description": "For everyday questions", "max_input_tokens": 8000,
            "supports_vision": True, "supports_function_calling": False}  # fmt: skip
    add(name, info, input_cost_per_token=0.0000002, output_cost_per_token=0.0000006)
    add(f"{name}-rerank", {"type": "rerank"}, input_cost_per_token=0.0000001)
    add(f"{name}-image", {"type": "image"}, output_cost_per_image=0.5)
    add(f"{name}-later", {"type": "image", "only_batches": True}, output_cost_per_image=0.5)
    team = create(admin, "/team/new", max_budget=20)["team_id"]
    key = create(admin, "/key/generate", team_id=team)["key"]

    def allow(*models: str) -> None:
        create(admin, "/team/update", team_id=team, models=list(models))

    allow(name, f"{name}-rerank", f"{name}-later")

    # Without a prefix, all the names are of this platform.
    said = connect("connect", OTHER, key=key)
    assert "already exists here" in said
    assert name in said
    assert connect("connect", OTHER, "--prefix", "far-", key=key).count(key) == 0

    # What users see is the same as there.
    far = [f"far-{name}", f"far-{name}-rerank", f"far-{name}-image", f"far-{name}-later"]
    found, there = see(admin, public, models=far), see(admin, public, models=[name])
    assert set(found) == {far[0], far[1]}  # what is only for batches there cannot be used here
    kept = ("type", "description", "context_length", "architecture", "tools", "pricing")
    assert {field: found[far[0]][field] for field in kept} == {
        field: there[name][field] for field in kept
    }
    # Nobody gives way in the queue of the other platform.
    assert found[far[0]]["service_classes"]["flex"] == 1

    user = key_for(admin, *far)
    answer = chat(public, user, "Hello", far[0])
    assert answer.status_code == 200, answer.text
    assert answer.json()["model"] == far[0]
    ranked = public.post(
        "/api/queve/v1/rerank",
        headers={"Authorization": f"Bearer {user}"},
        json={"model": far[1], "query": "a", "documents": ["short", "a longer one"]},
    )
    assert ranked.raise_for_status().json()["results"][0]["index"] == 1

    # Again with other models there, and without writing the key.
    allow(name, f"{name}-image")
    deadline = time.monotonic() + 90  # LiteLLM remembers for a while what a project can use
    while "Added" not in (said := connect("connect", OTHER)):
        assert time.monotonic() < deadline, said
        time.sleep(3)
    assert f"Added: far-{name}-image" in said
    assert f"Removed: far-{name}-rerank" in said
    assert set(see(admin, public, models=far)) == {far[0], far[2]}
    assert "Added" not in connect("connect", OTHER)
    made = public.post(
        "/api/openai/v1/images/generations",
        headers={"Authorization": f"Bearer {user}"},
        json={"model": far[2], "prompt": "a cat"},
    )
    assert made.status_code == 200, made.text

    said = connect("status")
    assert OTHER in said
    assert "of 20 credits" in said
    assert key not in said
    # Neither in the database, nor in what the gateway says of its models.
    assert key not in admin.get("/model/info").text + admin.get("/credentials").text
    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "litellm", "litellm")
    assert far[0] in dump
    assert key not in dump

    connect("disconnect", OTHER)
    assert see(admin, public, models=far) == {}
    assert name in see(admin, public, models=[name])
    assert "caddy" not in connect("status")


def test_a_project_with_sensitive_data(
    admin: httpx2.Client, public: httpx2.Client, name: str, connect: Connect,
    add: Add,  # noqa: F811
) -> None:  # fmt: skip
    add(name, {"type": "chat"}, input_cost_per_token=0.0000002)
    connect("connect", OTHER, "--prefix", "far-", key=key_for(admin, name))
    careful = {"trusted_nodes": True}
    assert see(admin, public, models=[f"far-{name}"], metadata=careful) == {}
    answer = chat(public, key_for(admin, f"far-{name}", metadata=careful), "Hello", f"far-{name}")
    assert answer.status_code == 403, answer.text
    assert "another platform" in answer.json()["error"]["message"]


def test_the_faults_of_the_connection_are_not_of_the_user(
    admin: httpx2.Client, public: httpx2.Client, name: str, connect: Connect,
    add: Add,  # noqa: F811
) -> None:  # fmt: skip
    """Their key works and they have credits: a 401 or a 422 would say the opposite."""
    far = f"far-{name}"
    add(name, {"type": "chat"}, input_cost_per_token=0.0000002)
    key = key_for(admin, name, max_budget=0.00002)
    connect("connect", OTHER, "--prefix", "far-", key=key)
    # What is really of the user goes on as always.
    _, rejected = first_rejection(public, [key_for(admin, far, max_budget=1e-9)], far)
    assert (rejected.status_code, rejected.json()["error"]["type"]) == (422, "budget_exceeded")
    assert chat(public, "sk-wrong", "Hello", far).status_code == 401
    user = key_for(admin, far)
    _, answer = first_rejection(public, [user], far)
    assert answer.status_code == 503, answer.text
    assert "administrator" in answer.json()["error"]["message"]
    create(admin, "/key/delete", keys=[key])
    answer = chat(public, user, "Hello", far)
    assert answer.status_code == 503, answer.text
    assert "not valid" in connect("status")


def test_the_faults_of_the_connection_in_the_other_addresses(
    admin: httpx2.Client, public: httpx2.Client, name: str, connect: Connect,
    add: Add,  # noqa: F811
) -> None:  # fmt: skip
    """LiteLLM answers the errors of each one in its own way."""
    kinds = {"embeddings": "embedding", "images/generations": "image", "audio/speech": "speech"}
    for kind in kinds.values():
        add(f"{name}-{kind}", {"type": kind}, output_cost_per_image=0.1)
    key = key_for(admin, *(f"{name}-{kind}" for kind in kinds.values()))
    connect("connect", OTHER, "--prefix", "far-", key=key)
    create(admin, "/key/delete", keys=[key])
    user = key_for(admin, *(f"far-{name}-{kind}" for kind in kinds.values()))
    for path, kind in kinds.items():
        answer = public.post(
            f"/api/openai/v1/{path}",
            headers={"Authorization": f"Bearer {user}"},
            json={"model": f"far-{name}-{kind}", "input": "a", "prompt": "a", "voice": "a"},
        )
        assert answer.status_code == 503, (path, answer.text)
        assert "administrator" in answer.text, path


@pytest.mark.parametrize(
    ("address", "key", "said"),
    [
        (OTHER, "sk-wrong", "The key is not valid"),
        ("http://fake-engine:9000", "sk-any", "queve-nano 0.10 or newer"),
        ("http://nobody.example.org", "sk-any", "does not answer"),
        ("ftp://ai.example.org", "sk-any", "https://"),
    ],
)
def test_nothing_is_left_after_a_mistake(
    connect: Connect, admin: httpx2.Client, address: str, key: str, said: str
) -> None:
    with pytest.raises(subprocess.CalledProcessError) as error:
        connect("connect", address, key=key)
    assert said in error.value.stderr
    assert "Traceback" not in error.value.stderr
    assert key not in error.value.stderr
    assert json.loads(admin.get("/credentials").text)["credentials"] == []
