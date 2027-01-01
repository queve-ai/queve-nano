"""A machine that joins with the command that the administrator is given, exactly as it is."""

import contextlib
import json
import shlex
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx2
import pytest

from .conftest import PROJECT, Stack, chat

Nano = Callable[..., str]


class Machine:
    """An engine that only listens on the loopback of this machine, and its tunnel."""

    def __init__(self, stack: Stack, nano: Nano, name: str) -> None:
        self.stack, self.nano, self.name = stack, nano, name
        self.engine = "vllm"
        self.running = self.queue = 0
        self.priorities: list[int | None] = []
        self.free = threading.Event()  # to end the slow answers
        machine = self

        class Engine(BaseHTTPRequestHandler):
            def answer(self, content: str) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content.encode())

            def do_GET(self) -> None:
                if self.path == "/metrics":
                    counts = {"running": machine.running, "waiting": machine.queue}
                    lines = (f"vllm:num_requests_{key} {n}\n" for key, n in counts.items())
                    self.answer("".join(lines))
                    return
                model = {"id": "own-model", "owned_by": machine.engine, "max_model_len": 4096}
                self.answer(json.dumps({"object": "list", "data": [model]}))

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if "documents" in body:
                    results = [{"index": 0, "relevance_score": 0.5}]
                    self.answer(json.dumps({"results": results, "usage": {"total_tokens": 20}}))
                    return
                machine.priorities.append(body.get("priority"))
                machine.running += 1
                if "slow" in body["messages"][-1]["content"]:
                    machine.free.wait(60)
                machine.running -= 1
                message = {"role": "assistant", "content": machine.name}
                choice = {"index": 0, "finish_reason": "stop", "message": message}
                usage = {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}
                answer = {"id": "a", "object": "chat.completion", "created": 1, "usage": usage}
                self.answer(json.dumps({**answer, "model": body["model"], "choices": [choice]}))

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Engine)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        output = nano("nodes", "add", name, "--engine", f"127.0.0.1:{self.server.server_port}")
        self.container = f"{PROJECT}-{name}"
        start = output.index("docker run")
        self.command = shlex.split(output[start:].replace("\\\n", " "))
        self.command[self.command.index("--name") + 1] = self.container
        # This one is in the network of the machine: see compose.tests.yaml.
        self.command = [word.replace("https://caddy", stack.base_url) for word in self.command]

    def connect(self) -> None:
        subprocess.run(self.command, check=True, capture_output=True)

    def disconnect(self) -> None:
        subprocess.run(["docker", "rm", "--force", self.container], check=True, capture_output=True)  # noqa: S607

    def state(self) -> str:
        lines = self.nano("nodes", "list").splitlines()
        return next(line for line in lines if line.startswith(f"{self.name} "))


def every_address(public: httpx2.Client, key: str, model: str) -> dict[str, httpx2.Response]:
    """The same model in all of them: LiteLLM answers the errors of each one in its own way."""
    openai, own = "/api/openai/v1", "/api/queve/v1"
    asked: dict[str, dict[str, Any]] = {
        f"{openai}/embeddings": {"input": "a"},
        f"{openai}/images/generations": {"prompt": "a"},
        f"{openai}/audio/speech": {"input": "a", "voice": "a"},
        f"{own}/rerank": {"query": "a", "documents": ["a"]},
        f"{openai}/decisions": {
            "input": "a",
            "questions": [
                {
                    "type": "choice",
                    "instructions": "a?",
                    "choices": [{"value": "a"}, {"value": "b"}],
                }
            ],
        },
    }
    headers = {"Authorization": f"Bearer {key}"}
    answers = {
        path: public.post(path, headers=headers, json={"model": model, **body})
        for path, body in asked.items()
    }
    path = f"{openai}/audio/transcriptions"
    file = {"file": ("a.wav", b"RIFF", "audio/wav")}
    answers[path] = public.post(path, headers=headers, data={"model": model}, files=file)
    return answers


def wait(condition: Callable[[], Any], seconds: float = 40) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "it takes too long"
        time.sleep(0.5)


@pytest.fixture
def machine(stack: Stack, nano: Nano, name: str) -> Iterator[Callable[[str], Machine]]:
    machines: list[Machine] = []

    def create(suffix: str) -> Machine:
        machines.append(Machine(stack, nano, f"{name}-{suffix}"))
        return machines[-1]

    yield create
    for item in machines:
        item.free.set()
        item.disconnect()
        with contextlib.suppress(subprocess.CalledProcessError):  # one is removed by its test
            nano("nodes", "remove", item.name, "--now")
        item.server.shutdown()


@pytest.fixture
def key(admin: httpx2.Client) -> str:
    return str(admin.post("/key/generate", json={}).raise_for_status().json()["key"])


def test_the_length_of_a_model_that_was_published_before_its_engine_said_it(  # noqa: PLR0913, PLR0917
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, admin: httpx2.Client,
    key: str, name: str,
) -> None:  # fmt: skip
    """As in a managed node. LiteLLM says that it has the one of another machine with that model."""
    node = machine("a")
    node.connect()
    wait(lambda: "own-model" in node.state())
    nano("nodes", "approve", node.name, "--name", name)
    body = {
        "model_name": f"{name}-late",
        "litellm_params": {"model": "hosted_vllm/own-model", "api_base": "http://nowhere/v1"},
        "model_info": {"type": "chat", "node": node.name, "node_model": "own-model"},
    }
    late = admin.post("/model/new", json=body).raise_for_status().json()["model_id"]
    headers = {"Authorization": f"Bearer {key}"}

    def length() -> int | None:
        models = public.get("/api/queve/v1/models", headers=headers).json()["data"]
        return next((m["context_length"] for m in models if m["id"] == f"{name}-late"), None)

    try:
        wait(lambda: length() == 4096)
    finally:
        admin.post("/model/delete", json={"id": late}).raise_for_status()


def test_a_machine_brings_its_engine(
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, key: str, name: str
) -> None:
    first = machine("a")
    assert "never" in first.state()
    # It has neither ports nor privileges.
    assert "--publish" not in first.command
    assert "--privileged" not in first.command
    first.connect()
    wait(lambda: "own-model" in first.state())
    assert "vLLM" in first.state()

    # Until it is approved, nobody can use it.
    assert chat(public, key, "Hello", model="own-model").status_code == 400
    nano("nodes", "approve", first.name, "--name", name, "--input-price", "100000")
    wait(lambda: chat(public, key, "Hello", model=name).status_code == 200)
    answer = chat(public, key, "Hello", model=name)
    assert answer.json()["choices"][0]["message"]["content"] == first.name
    assert float(answer.headers["x-litellm-response-cost"]) == pytest.approx(1.00002)

    # Another node with the same model has the same price.
    second = machine("b")
    second.connect()
    wait(lambda: "own-model" in second.state())
    assert "100000" in nano("nodes", "approve", second.name, "--name", name)

    def answers() -> set[str]:
        found = [chat(public, key, "Hello", model=name) for _ in range(8)]
        # An error is one more answer: there can be some until a node that is away is withdrawn.
        return {
            response.json()["choices"][0]["message"]["content"]
            if response.status_code == 200
            else response.text
            for response in found
        }

    wait(lambda: answers() == {first.name, second.name})

    # What users see of it: the two machines say the same.
    headers = {"Authorization": f"Bearer {key}"}
    models = public.get("/api/queve/v1/models", headers=headers).raise_for_status().json()["data"]
    (model,) = [model for model in models if model["id"] == name]
    assert (model["type"], model["tools"]) == ("chat", None)
    assert model["pricing"][0] == {
        "for": "input", "credits": 100000, "per": 1000000, "unit": "token",
    }  # fmt: skip

    # With an answer in progress, the pause waits for it.
    first.free.clear()
    results: list[httpx2.Response] = []
    slow = [
        threading.Thread(target=lambda: results.append(chat(public, key, "slow", model=name)))
        for _ in range(20)  # each one goes to any of the two nodes
    ]
    second.free.set()
    for thread in slow:
        thread.start()
    wait(lambda: first.running)
    paused = threading.Thread(target=lambda: nano("nodes", "pause", first.name))
    paused.start()
    wait(lambda: "paused" in first.state())
    time.sleep(3)
    assert paused.is_alive()
    assert answers() == {second.name}
    first.free.set()
    paused.join(30)
    assert not paused.is_alive()
    for thread in slow:
        thread.join(30)
    assert [response.status_code for response in results] == [200] * 20

    nano("nodes", "resume", first.name)
    wait(lambda: answers() == {first.name, second.name})
    # One that goes away without a warning.
    second.disconnect()
    wait(lambda: "away" in second.state())
    wait(lambda: answers() == {first.name})
    second.connect()
    wait(lambda: answers() == {first.name, second.name})


def test_a_model_is_available_while_one_of_its_machines_is(
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, key: str, name: str
) -> None:
    node = machine("a")
    node.connect()
    wait(lambda: "own-model" in node.state())
    nano("nodes", "approve", node.name, "--name", name)
    headers = {"Authorization": f"Bearer {key}"}

    def available() -> bool:
        found = public.get("/api/queve/v1/models", headers=headers).raise_for_status().json()
        return any(model["available"] for model in found["data"] if model["id"] == name)

    wait(available)
    nano("nodes", "pause", node.name)
    wait(lambda: not available())
    nano("nodes", "resume", node.name)
    wait(available)


def test_a_reranker_in_llama_cpp(
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, key: str, name: str
) -> None:
    """For the gateway it is not a provider like OpenAI, which has no rerankers."""
    node = machine("a")
    node.engine = "llamacpp"
    node.connect()
    wait(lambda: "llama.cpp" in node.state())
    nano("nodes", "approve", node.name, "--name", name, "--type", "rerank", "--input-price", "1")
    headers = {"Authorization": f"Bearer {key}"}
    body = {"model": name, "query": "a", "documents": ["one"]}

    def ask() -> httpx2.Response:
        return public.post("/api/queve/v1/rerank", headers=headers, json=body)

    wait(lambda: ask().status_code == 200)
    assert ask().json()["results"][0]["relevance_score"] == pytest.approx(0.5)
    models = public.get("/api/queve/v1/models", headers=headers).json()["data"]
    found = next(model for model in models if model["id"] == name)
    assert found["type"] == "rerank"
    assert found["service_classes"] == {"flex": 1, "batch": 0.25}


def test_each_node_has_its_projects(
    machine: Callable[[str], Machine],
    nano: Nano,
    admin: httpx2.Client,
    public: httpx2.Client,
    name: str,
) -> None:
    def project(suffix: str, *, careful: bool) -> str:
        body = {"team_id": f"{name}-{suffix}", "metadata": {"trusted_nodes": careful}}
        admin.post("/team/new", json=body).raise_for_status()
        answer = admin.post("/key/generate", json={"team_id": body["team_id"]})
        return str(answer.raise_for_status().json()["key"])

    owner, other = project("owner", careful=False), project("other", careful=False)
    careful = project("careful", careful=True)
    node = machine("p")
    node.connect()
    wait(lambda: "own-model" in node.state())
    nano("nodes", "approve", node.name, "--name", name)

    def results() -> list[int]:
        return [chat(public, key, "Hello", model=name).status_code for key in keys]

    keys = [owner, other, careful]
    wait(lambda: results() == [200, 200, 403])
    batch = send_batch(public, other, name, ["Hello"] * 3)
    wait(lambda: batch()["status"] == "completed")
    nano("nodes", "access", node.name, "--project", f"{name}-owner")
    assert f"only for {name}-owner" in node.state()
    wait(lambda: results() == [200, 403, 403])
    # A batch waits, because another machine can come.
    batch = send_batch(public, other, name, ["Hello"] * 3)
    wait(lambda: batch()["status"] == "in_progress")
    time.sleep(3)
    assert batch()["request_counts"] == {"total": 3, "completed": 0, "failed": 0}
    nano("nodes", "access", node.name, "--trusted")
    wait(lambda: results() == [200, 200, 200])
    wait(lambda: batch()["status"] == "completed")
    # The engines of the platform are for everybody.
    assert chat(public, careful, "Hello").status_code == 200
    with pytest.raises(subprocess.CalledProcessError):
        nano("nodes", "access", node.name, "--project", f"{name}-wrong")


def test_its_owner_goes_first(
    machine: Callable[[str], Machine],
    nano: Nano,
    admin: httpx2.Client,
    public: httpx2.Client,
    owner_script: Callable[[str], Path],
) -> None:
    node = machine("o")
    name = f"{node.name}-model"
    key = admin.post("/key/generate", json={}).raise_for_status().json()["key"]
    node.connect()
    wait(lambda: "own-model" in node.state())
    admin.post("/team/new", json={"team_id": name}).raise_for_status()
    owner = admin.post("/key/generate", json={"team_id": name}).raise_for_status().json()["key"]
    nano("nodes", "approve", node.name, "--name", name)
    nano("nodes", "access", node.name, "--first", name)
    wait(lambda: chat(public, key, "Hello", model=name).status_code == 200)

    def priority(secret: str) -> int | None:
        assert chat(public, secret, "Hello", model=name).status_code == 200
        return node.priorities[-1]

    wait(lambda: priority(owner) == -10)
    assert priority(key) is None

    # Their program waits for the answers, and then the machine is theirs until it ends.
    script = owner_script(node.name)
    folder = script.parent
    slow = threading.Thread(target=lambda: chat(public, key, "slow", model=name))
    slow.start()
    wait(lambda: node.running)
    program = f"touch {folder}/started; while [ ! -e {folder}/end ]; do sleep 0.2; done; exit 3"
    with subprocess.Popen([script, "sh", "-c", program]) as running:
        try:
            wait(lambda: "its owner is using it" in node.state())
            time.sleep(3)
            assert not (folder / "started").exists()
            node.free.set()
            slow.join(30)
            wait((folder / "started").exists)
            # It is not forbidden: it comes back.
            answer = chat(public, key, "Hello", model=name)
            assert (answer.status_code, answer.headers["Retry-After"]) == (503, "5"), answer.text
            assert "Model is blocked" in answer.json()["error"]["message"]
            for path, said in every_address(public, key, name).items():
                assert said.status_code == 503, (path, said.text)
                assert "Model is blocked" in said.text, path
                assert said.headers.get("Retry-After") == "5", path
            (folder / "end").touch()
            assert running.wait(30) == 3
        finally:  # if not, a failure waits for the program for ever
            (folder / "end").touch()
    wait(lambda: chat(public, key, "Hello", model=name).status_code == 200)
    for path in ("take", "return"):
        assert public.post(f"/nodes/{path}").status_code == 401
        assert public.post(f"/nodes/{path}", auth=(node.name, "wrong")).status_code == 401


def test_its_metrics_are_with_the_others(
    machine: Callable[[str], Machine], nano: Nano, stack: Stack, public: httpx2.Client
) -> None:
    node = machine("m")
    node.connect()
    wait(lambda: "own-model" in node.state())
    with httpx2.Client(base_url=stack.url("prometheus", 9090), timeout=30) as prometheus:

        def value(expression: str) -> str:
            params = {"query": expression.replace("NODE", f'node="{node.name}"')}
            found = prometheus.get("/api/v1/query", params=params).raise_for_status().json()
            return "".join(item["value"][1] for item in found["data"]["result"])

        # Nobody writes the node in the configuration of Prometheus.
        wait(lambda: value("up{NODE}") == "1", 60)
        assert value("vllm:num_requests_running{NODE}") == "0"
        wait(lambda: value("nano_node_ready{NODE}") == "1")
        # Out of its hours, nobody has to receive an alert.
        another = (datetime.now(UTC) - timedelta(days=2)).strftime("%a").lower()
        nano("nodes", "hours", node.name, f"{another} 0-24")
        wait(lambda: value("nano_node_paused{NODE}") == "1")
        nano("nodes", "hours", node.name, "")
        wait(lambda: value("nano_node_paused{NODE}") == "0")
        nano("nodes", "pause", node.name)
        wait(lambda: value("nano_node_ready{NODE}") == "0")
        assert value("nano_node_paused{NODE}") == "1"
        node.disconnect()
        wait(lambda: value("up{NODE}") == "0")
    for path in ("/internal/metrics", "/internal/nodes", f"/internal/nodes/{node.name}/metrics"):
        assert node.name not in public.get(path).text
        assert "vllm" not in public.get(path).text


def test_a_removal_waits_for_the_answers(
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, key: str, name: str
) -> None:
    node = machine("a")
    node.connect()
    wait(lambda: "own-model" in node.state())
    nano("nodes", "approve", node.name, "--name", name)
    wait(lambda: chat(public, key, "Hello", model=name).status_code == 200)
    results: list[httpx2.Response] = []
    slow = threading.Thread(target=lambda: results.append(chat(public, key, "slow", model=name)))
    slow.start()
    wait(lambda: node.running)
    removed = threading.Thread(target=lambda: nano("nodes", "remove", node.name))
    removed.start()
    time.sleep(3)
    assert removed.is_alive()
    node.free.set()
    slow.join(30)
    removed.join(30)
    assert results[0].status_code == 200
    assert node.name not in nano("nodes", "list")
    assert chat(public, key, "Hello", model=name).status_code == 400  # it no longer exists


def test_a_node_only_opens_its_own_port(machine: Callable[[str], Machine]) -> None:
    node = machine("c")
    own = node.command[-1]
    port = int(own.split(":")[2])
    node.command.insert(node.command.index("client") + 1, "--max-retry-count=1")
    node.command.remove("--detach")
    policy = node.command.index("--restart")
    del node.command[policy : policy + 2]
    time.sleep(6)  # its password already works
    remotes = (own.replace(str(port), str(port + 1)), "9999:postgres:5432", "9999:socks", own)
    for remote in remotes:
        node.command[-1] = remote
        with contextlib.suppress(subprocess.TimeoutExpired):  # with its own, it stays
            subprocess.run(node.command, capture_output=True, timeout=5, check=False)
        logs = ["docker", "logs", node.container]
        done = subprocess.run(logs, capture_output=True, text=True, check=True)
        assert ("Connected" in done.stdout + done.stderr) == (remote == own), remote
        node.disconnect()


def send_batch(
    public: httpx2.Client, key: str, model: str, texts: list[str]
) -> Callable[[], dict[str, Any]]:
    """It returns how to see it."""
    lines = [
        {
            "custom_id": str(number),
            "method": "POST",
            "url": "/v1/chat/completions",
            "body": {"model": model, "messages": [{"role": "user", "content": text}]},
        }
        for number, text in enumerate(texts)
    ]
    headers = {"Authorization": f"Bearer {key}"}
    file = public.post(
        "/api/openai/v1/files",
        headers=headers,
        data={"purpose": "batch"},
        files={"file": ("a.jsonl", "\n".join(map(json.dumps, lines)))},
    ).raise_for_status()
    options = {"endpoint": "/v1/chat/completions", "completion_window": "24h"}
    created = public.post(
        "/api/openai/v1/batches",
        headers=headers,
        json={**options, "input_file_id": file.json()["id"]},
    ).raise_for_status()
    url = f"/api/openai/v1/batches/{created.json()['id']}"
    return lambda: dict(public.get(url, headers=headers).json())


def test_a_batch_waits_for_its_node(
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, key: str, name: str
) -> None:
    node = machine("d")
    node.connect()
    wait(lambda: "own-model" in node.state())
    nano("nodes", "approve", node.name, "--name", name)
    wait(lambda: chat(public, key, "Hello", model=name).status_code == 200)
    nano("nodes", "pause", node.name)

    batch = send_batch(public, key, name, ["Hello"] * 3)
    wait(lambda: batch()["status"] == "in_progress")
    time.sleep(3)
    assert batch()["request_counts"] == {"total": 3, "completed": 0, "failed": 0}
    nano("nodes", "resume", node.name)
    wait(lambda: batch()["status"] == "completed")
    assert batch()["request_counts"] == {"total": 3, "completed": 3, "failed": 0}


def test_a_batch_waits_while_the_engine_has_a_queue(
    machine: Callable[[str], Machine], nano: Nano, public: httpx2.Client, key: str, name: str
) -> None:
    node = machine("q")
    node.connect()
    wait(lambda: "own-model" in node.state())
    nano("nodes", "approve", node.name, "--name", name)
    wait(lambda: chat(public, key, "Hello", model=name).status_code == 200)
    batch = send_batch(public, key, name, ["slow"] + ["Hello"] * 9)
    wait(lambda: node.running)
    node.queue = 1
    # Some are sent until the metrics say it.
    time.sleep(15)
    done = batch()["request_counts"]["completed"]
    more = send_batch(public, key, name, ["Hello"] * 3)
    time.sleep(8)
    assert batch()["request_counts"]["completed"] == done
    assert more()["request_counts"] == {"total": 3, "completed": 0, "failed": 0}
    # People are not held.
    assert chat(public, key, "Hello", model=name).status_code == 200
    node.queue = 0
    node.free.set()
    wait(lambda: batch()["status"] == more()["status"] == "completed")


def test_mistakes(machine: Callable[[str], Machine], nano: Nano) -> None:
    node = machine("e")
    for command, message in {
        ("add", node.name): "already exists",
        ("add", "Lab 1"): "use lower case",
        ("approve", node.name): "has no models",
        ("pause", "other"): "There is no node",
    }.items():
        with pytest.raises(subprocess.CalledProcessError) as error:
            nano("nodes", *command)
        assert message in error.value.stderr
