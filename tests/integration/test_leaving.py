"""The gateway is replaced while many people ask, and nobody is left without an answer."""

import re
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest

from .conftest import ROOT

GATEWAY = ROOT / "editions/models-api"
COMPOSE = (GATEWAY / "compose.yaml").read_text(encoding="utf-8")
# The web server of the gateway, with our file, and answers as slow as the ones of LiteLLM.
SERVER = """
import asyncio, os, sys, time
import uvicorn
sys.path.insert(0, "/etc/litellm")
import leaving

async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            message = await receive()
            await send({"type": message["type"] + ".complete"})
            if message["type"].endswith("shutdown"):
                return
    await receive()
    time.sleep(0.02)
    await asyncio.sleep(3 if scope["path"] == "/long" else 0.02)
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})

if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=4000, workers=int(sys.argv[1]))
"""


def docker(*args: str) -> str:
    command = ["docker", *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(params=[1, 3])
def platform(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[tuple[str, Path, int]]:
    """An entry with the part of the real file that reaches the gateway."""
    name = f"nano-leaving-test-{request.param}"
    caddyfile = (GATEWAY / "caddy/Caddyfile").read_text(encoding="utf-8")
    found = re.search(r"(?ms)^\(gateway\) \{.*?^\}", caddyfile)
    image = re.search(r"image: (caddy:\S+)", COMPOSE)
    assert found
    assert image
    text = f"{{\n\tadmin off\n}}\n{found[0]}\n:80 {{\n\timport gateway\n}}\n"
    (tmp_path / "Caddyfile").write_text(text, encoding="utf-8")
    (tmp_path / "server.py").write_text(SERVER, encoding="utf-8")
    docker("network", "create", name)
    try:
        docker(
            "run", "--detach", "--name", f"{name}-entry", "--network", name,
            "--publish", "127.0.0.1::80",
            "--volume", f"{tmp_path}/Caddyfile:/etc/caddy/Caddyfile:ro", image[1],
        )  # fmt: skip
        yield name, tmp_path, request.param
    finally:
        left = docker("ps", "--all", "--quiet", "--filter", f"name=^{name}-").split()
        docker("rm", "--force", "--volumes", *left)
        docker("network", "rm", name)


def test_nobody_loses_a_question(platform: tuple[str, Path, int]) -> None:
    name, folder, processes = platform
    image = re.search(r"image: (ghcr.io/berriai/litellm\S+)", COMPOSE)
    assert image
    address = f"http://{docker('port', f'{name}-entry', '80')}"
    answers: list[int] = []
    stop = threading.Event()

    def start(number: int) -> None:
        docker(
            "run", "--detach", "--name", f"{name}-{number}",
            "--network", name, "--network-alias", "litellm",
            "--volume", f"{folder}/server.py:/app/server.py:ro",
            "--volume", f"{GATEWAY}/litellm/leaving.py:/etc/litellm/leaving.py:ro",
            "--workdir", "/app", "--entrypoint", "python3", image[1], "server.py", str(processes),
        )  # fmt: skip
        ready = "import urllib.request as r; r.urlopen('http://127.0.0.1:4000')"
        deadline = time.monotonic() + 60
        while True:
            command = ["docker", "exec", f"{name}-{number}", "python3", "-c", ready]
            if not subprocess.run(command, check=False, capture_output=True).returncode:
                return
            assert time.monotonic() < deadline
            time.sleep(0.5)

    def ask(path: str) -> None:
        with httpx2.Client(base_url=address, timeout=30) as client:
            while not stop.is_set():
                answers.append(client.post(path, json={}).status_code)

    start(0)
    people = [threading.Thread(target=ask, args=[path]) for path in ["/long", *["/"] * 10]]
    for person in people:
        person.start()
    try:
        for number in range(1, 4):
            start(number)
            docker("stop", "--time", "60", f"{name}-{number - 1}")
    finally:
        stop.set()
        for person in people:
            person.join()
    assert len(answers) > 100
    assert set(answers) == {200}
