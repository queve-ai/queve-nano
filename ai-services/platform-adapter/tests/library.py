"""The documents (services/documents) in the container, for its tests: the executor of its conversions in the process of the tests, with
the doubles of docling, GROBID and Gotenberg (gpu-services/conversion/tests/doubles.py), and the doubles of the models of queve behind
queve-nano, whose LiteLLM is asked for a reranker (/v1/rerank) only where the place has registered one."""

from __future__ import annotations

import contextlib
import importlib.util
import json
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import httpx
from queve_common.executors import server as executor_server
from queve_common.model_doubles.server import Settings, make_server

from people import ROOT, People, container
from running import serving
from test_container import free_port

CONVERSION, EMBEDDING = ROOT / "gpu-services/conversion", "bge-m3"
ON = {"QUEVE_SERVICES": "documents", "ADAPTER_MODELS": f"chat=llm,embedding={EMBEDDING}", "SERVICES_PERIOD": "1",
      "FEATURE_DOCUMENT_PROCESSOR": "true", "FEATURE_JOBS_DOCUMENTS": "true",
      "FEATURE_CHAT_PROCESSOR": "true", "CHAT_PROCESSOR_CONTEXTS": "llm:32768"}


def _module(name: str, path: Path, *, package: bool = False) -> ModuleType:
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path / "__init__.py" if package else path,
                                                      submodule_search_locations=[str(path)] if package else None)
        assert spec and spec.loader
        sys.modules[name] = module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return sys.modules[name]


pdf = _module("conversion_documents", CONVERSION / "tests/documents.py").pdf
doubles = _module("conversion_doubles", CONVERSION / "tests/doubles.py")


@contextlib.contextmanager
def serve(server) -> Iterator[str]:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


class Library(People):
    """queve-nano with the doubles of the models. `asked`: each request of a model, (path, key, body). `dimensions`, of the vectors."""

    def __init__(self, chat: str, embeddings: str):
        super().__init__()
        self.models = {"/v1/chat/completions": chat, "/v1/embeddings": embeddings}
        self.bodies: list[tuple[str, str, dict]] = []
        self.denies: dict[str, tuple[int, dict]] = {}           # what a route of the models answers to everyone, instead

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, key = request.url.path, request.headers.get("Authorization", "").removeprefix("Bearer ")
        if path == "/v1/rerank" and path not in self.models:
            self.bodies.append((path, key, {}))
            return httpx.Response(404, json={"detail": "Not Found"})
        if path not in self.models or key not in self.keys or self.refuses:
            return super().__call__(request)
        body = json.loads(request.content)
        self.bodies.append((path, key, body))
        allowed = next((p["models"] for p in self.projects if p["id"] == self.keys[key].get("team_id")), None)
        if allowed is not None and body["model"] not in allowed:
            return httpx.Response(403, json={"error": {"message": f"team not allowed to access model {body['model']}",
                                                       "type": "team_model_access_denied", "code": "403"}})
        if denied := self.denies.get(path):
            return httpx.Response(denied[0], json={"error": denied[1]})
        time.sleep(self.takes)
        body.pop("service_tier", None)
        found = httpx.post(self.models[path] + path, json=body, timeout=60)
        return httpx.Response(found.status_code, content=found.content, headers={"Content-Type": found.headers["Content-Type"]})

    def who(self, key: str) -> dict:
        return self.keys[key]


@contextlib.contextmanager
def behind(folder: Path, *, dimensions: int = 1024) -> Iterator[tuple[Library, dict[str, str]]]:
    """queve-nano with its models, and the settings that say where the executor and its tools are."""
    _module("executors_conversion", CONVERSION / "executor", package=True)
    _module("executors_documents", ROOT / "services/documents/executor", package=True)
    folder.mkdir(parents=True, exist_ok=True)
    double, tools = doubles.start()
    try:
        with (serve(make_server(("127.0.0.1", 0), Settings(engine="vllm", served_name="llm"))) as chat,
              serve(make_server(("127.0.0.1", 0), Settings(engine="vllm", runner="pooling", served_name=EMBEDDING, dimensions=dimensions))) as vectors,
              serve(executor_server.make_server(("127.0.0.1", 0), executor_server.Executor(folder))) as executor):
            people = Library(chat, vectors)
            with serving(lambda request: people(request)) as people.url:
                yield people, {"SERVICES_EXECUTORS": executor, "SERVICES_TOOLS": f"docling={double},pdf-render={double},grobid={double}"}
    finally:
        tools.shutdown()
        tools.server_close()


@contextlib.contextmanager
def library(folder: Path, people: Library, database: str, files: Path | None = None, **more: str) -> Iterator[str]:
    port = free_port()
    with container(folder, people, port, files, **ON | {"SERVICE_DATABASE_URL": database, "SERVICES_INTERNAL_URL": f"http://localhost:{port}",
                                                        "ADAPTER_APPLICATIONS_URL": f"{people.url}/applications"} | more) as url:
        yield url


def until(ask: Callable, good: Callable, seconds: float = 30):
    """What `ask` answers, once it is `good`."""
    end = time.monotonic() + seconds
    while not good(found := ask()):
        assert time.monotonic() < end, found
        time.sleep(0.1)
    return found
