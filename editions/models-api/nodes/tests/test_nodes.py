import argparse
import asyncio
import json
import re
from typing import Any

import httpx2
import pytest
from nano_nodes.nodes import (
    add_arguments,
    address,
    choose,
    describe,
    fingerprint,
    given_prices,
    gpu_numbers,
    in_progress,
    new_prices,
    requests,
    usable,
    users,
)


def test_a_password_only_opens_its_port() -> None:
    nodes = [{"name": "lab", "password": "secret", "port": 20001}]
    ((user, (expression,)),) = json.loads(users(nodes)).items()
    assert user == "lab:secret"
    assert re.search(expression, "R:0.0.0.0:20001")
    for other in ("R:0.0.0.0:200011", "R:0.0.0.0:20002", "0.0.0.0:20001", "postgres:5432", "socks"):
        assert not re.search(expression, other)


def test_the_platform_is_always_recognized() -> None:
    assert fingerprint("one") == fingerprint("one") != fingerprint("two")
    assert re.fullmatch(r"[\w+/]{43}=", fingerprint("one"), re.ASCII)


@pytest.mark.parametrize(
    ("metrics", "expected"),
    [
        (
            'vllm_omni:num_requests_running{model_name="a"} 2.0\n'
            'vllm_omni:num_requests_waiting{model_name="a"} 0.0\n'
            'vllm:num_requests_waiting{model_name="a",stage="1"} 3.0',
            2,
        ),
        (
            'vllm:num_requests_running{model_name="a b"} 2.0\nvllm:num_requests_waiting{a="b"} 1.0',
            3,
        ),
        ('vllm:num_requests_waiting_by_reason{reason="capacity"} 4.0\n', None),
        ('sglang:num_running_reqs{a="b"} 1.0\nsglang:num_queue_reqs{a="b"} 0.0\n', 1),
        ("llamacpp:requests_processing 0\nllamacpp:requests_deferred 0\n", 0),
        ("# HELP vllm:num_requests_running 5\nother 7\n", None),
    ],
)
def test_requests_of_each_engine(metrics: str, expected: int | None) -> None:
    assert requests(metrics) == expected


@pytest.mark.parametrize(("status", "expected"), [(503, 1), (400, 0)])
def test_an_engine_of_music_says_if_it_is_busy(status: int, expected: int) -> None:
    async def ask() -> int | None:
        transport = httpx2.MockTransport(lambda _: httpx2.Response(status))
        async with httpx2.AsyncClient(transport=transport, base_url="http://engine") as client:
            return await in_progress(client, {"engine": "audio.cpp", "models": [{"id": "a"}]})

    assert asyncio.run(ask()) == expected


@pytest.mark.parametrize(("status", "expected"), [("generating", 1), ("completed", 0)])
def test_an_engine_of_images_says_if_it_is_busy(
    monkeypatch: pytest.MonkeyPatch, status: str, expected: int
) -> None:
    asked = []

    async def at_once(_: float) -> None:
        pass

    def answer(request: httpx2.Request) -> httpx2.Response:
        asked.append(request.url.path)
        return httpx2.Response(200, json={"id": "job_1", "status": status})

    async def ask() -> int | None:
        monkeypatch.setattr("nano_nodes.nodes.asyncio.sleep", at_once)
        transport = httpx2.MockTransport(answer)
        async with httpx2.AsyncClient(transport=transport, base_url="http://engine") as client:
            return await in_progress(client, {"engine": "stable-diffusion.cpp", "models": []})

    assert asyncio.run(ask()) == expected
    # What it leaves waiting is taken away.
    assert ("/sdcpp/v1/jobs/job_1/cancel" in asked) == bool(expected)


def test_engines() -> None:
    vllm = {"data": [{"id": "a", "owned_by": "vllm", "max_model_len": 4096}]}
    assert describe(vllm) == ("vLLM", [{"id": "a", "context": 4096}])
    llama = {
        "data": [{"id": "b", "owned_by": "llamacpp", "meta": {"n_ctx": 8192, "n_ctx_train": 40960}}]
    }
    assert describe(llama) == ("llama.cpp", [{"id": "b", "context": 8192}])
    assert describe({"data": [{"id": "c"}]}) == ("unknown", [{"id": "c", "context": None}])


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, True),
        ({"paused": True}, False),
        ({"present": False}, False),
        ({"models": []}, False),
        ({"open": False}, False),
        ({"closing": True}, False),
        ({"taken": True}, False),
    ],
)
def test_usable(change: dict[str, Any], expected: bool) -> None:
    state = {"present": True, "paused": False, "taken": False}
    state |= {"open": True, "closing": False}
    node = {**state, "models": [{"id": "m"}], **change}
    assert usable(node, "m") is expected
    assert not usable(None, "m")


def test_choose() -> None:
    node: dict[str, Any] = {"name": "lab", "models": [{"id": "a"}, {"id": "b"}]}
    assert choose(node, "b") == "b"
    for model in (None, "c"):
        with pytest.raises(ValueError, match="a, b"):
            choose(node, model)


@pytest.mark.parametrize("text", ["8000", "a:b", "a:1 --privileged", "$(id):1"])
def test_invalid_address(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        address(text)


@pytest.mark.parametrize("text", ["", "all", "0,", "0,0", "-1", "0 1"])
def test_wrong_gpus(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        gpu_numbers(text)


def test_the_gpus_are_optional() -> None:
    parser = argparse.ArgumentParser()
    add_arguments(parser)
    engine = ["engine", "lab", "vllm", "--model", "a/b", "--name", "b"]
    assert parser.parse_args(engine).gpus is None
    assert parser.parse_args([*engine, "--gpus", "0,1"]).gpus == "0,1"


@pytest.mark.parametrize(
    ("options", "cost", "expected"),
    [
        ("", None, {"input": 1.0, "output": 2.0}),
        ("--output-price 5", None, {"input": 1.0, "output": 5.0}),
        ("--image-price 0.01", None, {"image": 0.01}),
        ("--character-price 3", None, {"character": 3.0}),
        ("--audio-price 0.1", None, {"audio": 0.1}),
        ("--music-price 0.6", None, {"music": 0.6}),
        ("", {"output_cost_per_image": 0.02, "input_cost_per_token": 0}, {"image": 0.02}),
        ("--image-price 0.01", {"output_cost_per_image": 0.02}, {"image": 0.01}),
        ("--image-price 0.01", {"input_cost_per_token": 0.02}, {"image": 0.01}),
        ("", {"input_cost_per_token": 0}, {"input": 0, "output": 0}),
    ],
)
def test_prices(options: str, cost: dict[str, Any] | None, expected: dict[str, float]) -> None:
    parser = argparse.ArgumentParser()
    add_arguments(parser)
    args = parser.parse_args(["approve", "lab", *options.split()])
    same = [{"model_info": cost}] if cost else []
    assert new_prices(given_prices(args), same) == expected
