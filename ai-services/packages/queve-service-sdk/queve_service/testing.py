"""The plugin of pytest of the SDK (its entry point pytest11): the double of queve for the tests of a service.

    queve      the double of queve (double.Double) of the service of the test (the folder with its manifest, upwards
                from the test), with the project, the person, the token and the key of the standalone mode: the
                connection of the service talks to it during the test (web.use), and what it asked is in
                `queve.requests`, its events in `queve.events`, its deletions in `queve.deletions`; the models
                (`queve.models`) are its doubles (model_double.py), with their `answer`, `refuse` and `unavailable`;
                its own files (service.files), in a folder of the test; `queve.run(job, outputs)` carries a job of
                a type of the service through its hooks, as queve's Distribution

    deployed_queve  the deployed queve of the mode «against queve» (QUEVE_URL and QUEVE_API_KEY): an httpx client at
                its address with the key of API of a member of a project there (`client`: what the person of the key
                spent, what its public API says), and the identifier of that project (`project`). Without QUEVE_URL,
                the test is skipped

    @pytest.mark.queve  a test that runs only against a deployed queve where the service is not installed: the service
                in the process of the test, which asks the public API and the models of that queve with the key
                (scripts/service-dev.sh test --queve <url>; scripts/test.sh against-queve <name>, against a slot of
                the deployment that is running, without restarting it)

    registered_queve  a queve that is running with the service registered in it on demand, for the whole run of pytest: its
                process on this machine, with a database of its own, behind its tunnel (standalone/linked.py). As who uses it
                sees it (Registered): `client` with the key of API of a member of its project of development, `owner` with a
                token of management of that project (what makes queve call the service: a member added, the project deleted),
                `nobody` without any; `calls()`, what queve asked the process, and `wait()`

    @pytest.mark.registered  a test that runs only so: what queve does towards the service (its calls back, its events, its
                routes in the proxy, its page in the shell), which the double imitates and the mode «against queve» does not
                have (scripts/service-dev.sh test --registered; scripts/test.sh against-queve --registered <name>)

docs/service-development-guide.md, 8 and 13.5.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from .capabilities import MANIFEST

if TYPE_CHECKING:
    import httpx


def pytest_configure(config):
    # The tests that run only against a deployed queve (scripts/service-dev.sh test --queve <url>: -m queve), which
    # spend the quota of the project of the key (docs/service-development-guide.md, 8).
    config.addinivalue_line("markers", "queve: only against a deployed queve (scripts/service-dev.sh test --queve)")
    config.addinivalue_line("markers", "registered: only registered on demand in a queve that is running "
                                       "(scripts/service-dev.sh test --registered)")


def service_folder(path) -> Path | None:
    """The folder of the service of a test: the first one, upwards, with its manifest."""
    for folder in Path(path).resolve().parents:
        if (folder / MANIFEST).exists():
            return folder
    return None


@dataclass
class Deployed:
    """A deployed queve, as a program sees it with the key of a member (the fixture deployed_queve)."""
    url: str
    project: str
    client: httpx.Client       # at `url`, with the key


def _client(url: str, credential: str = ""):
    """An httpx client of a queve. Its CA, if it has one of its own (QUEVE_CA, which scripts/service-dev.sh adds to those of
    the system in SSL_CERT_FILE): httpx takes those of certifi otherwise."""
    import ssl

    import httpx

    cafile = os.environ.get("SSL_CERT_FILE")
    return httpx.Client(base_url=url, headers={"Authorization": f"Bearer {credential}"} if credential else {}, timeout=60,
                        verify=ssl.create_default_context(cafile=cafile) if cafile else True)


@pytest.fixture
def deployed_queve():
    url, key = os.environ.get("QUEVE_URL", "").rstrip("/"), os.environ.get("QUEVE_API_KEY", "")
    if not url or not key:
        pytest.skip("only against a deployed queve: QUEVE_URL and QUEVE_API_KEY (scripts/service-dev.sh test --queve)")
    with _client(url, key) as client:
        usage = client.get("/api/queve/v1/me/usage")
        assert usage.status_code == 200, f"{url} does not take the key: {usage.status_code} {usage.text[:200]}"
        yield Deployed(url, usage.json()["project"]["id"], client)


@dataclass
class Registered:
    """A queve with the service registered in it (the fixture registered_queve)."""
    url: str
    project: str             # its project of development
    client: httpx.Client     # with the key of API of a member of the project
    nobody: httpx.Client     # without credentials
    _owner: httpx.Client | None = field(repr=False)
    _calls: Path = field(repr=False)

    @property
    def owner(self):
        """httpx.Client with a token of management of the project; without one (QUEVE_PROJECT_TOKEN), the test is skipped."""
        if self._owner is None:
            pytest.skip("it needs a token of management of the project (QUEVE_PROJECT_TOKEN)")
        return self._owner

    def calls(self, path: str = "", **more) -> list[dict]:
        """What the process of the service was asked until now, in its order: {"method", "path", "status"} and, of an event,
        its type ("event"). Those of a path (its end) and with those values."""
        lines = self._calls.read_text(encoding="utf-8").splitlines() if self._calls.exists() else []
        return [c for c in map(json.loads, lines) if c["path"].endswith(path) and all(c.get(k) == v for k, v in more.items())]

    def wait(self, what, seconds: float = 60):
        """What `what()` gives, once it is something."""
        end = time.monotonic() + seconds
        while not (found := what()):
            assert time.monotonic() < end, f"not in {seconds:.0f} s; the process of the service was asked: {self.calls()[-10:]}"
            time.sleep(0.5)
        return found


# How long the service may wait for its name, and then start (its first time installs nothing: scripts/service-dev.sh did).
REGISTERED_WAIT, REGISTERED_SECONDS = 300, 480
ROUTED_SECONDS = 30


def routed(queve: Registered, paths: list[str]) -> None:
    """Until the proxy of queve takes to the service what is asked of its API: it reads the routes of a registration some
    seconds after it (compose.yaml, proxy-reload), and meanwhile the answer is that of an address of nobody. Asked with GET,
    whatever the service answers: what counts is that its process was asked."""
    import httpx

    path = next((p for p in paths if not set(p) & set("{*")), None)
    if path is None:                 # nothing of it is reached by the proxy
        return

    def asked() -> bool:
        with contextlib.suppress(httpx.TransportError):      # the reload closes the connections that were open
            queve.client.get(path)
        return bool(queve.calls(path, method="GET"))
    queve.wait(asked, ROUTED_SECONDS)


@pytest.fixture(scope="session")
def registered_queve(request, tmp_path_factory):
    url, key, enrolment = (os.environ.get(n, "") for n in ("QUEVE_URL", "QUEVE_API_KEY", "QUEVE_ENROLMENT"))
    if not (url and key and enrolment):
        pytest.skip("only registered in a queve: QUEVE_URL, QUEVE_ENROLMENT and QUEVE_API_KEY (scripts/service-dev.sh test "
                    "--registered)")
    folder = service_folder(request.node.items[0].path) if request.node.items else None
    assert folder is not None, "the tests are in the folder of a service"
    url, work = url.rstrip("/"), tmp_path_factory.mktemp("registered")
    ready, calls, log = work / "ready.json", work / "calls.jsonl", work / "service.log"
    with log.open("wb") as out:
        process = subprocess.Popen(
            [sys.executable, "-m", "queve_service.standalone.linked", str(folder), "--queve", url, "--noreload", "--wait",
             str(REGISTERED_WAIT), "--ready", str(ready), "--calls", str(calls)],
            stdout=out, stderr=subprocess.STDOUT, env={**os.environ, "STANDALONE_DB": str(work / "db.sqlite3")})

    def said() -> str:
        return "".join(f"\n    {line}" for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:])
    try:
        end = time.monotonic() + REGISTERED_SECONDS
        while not ready.exists():
            if process.poll() is not None or time.monotonic() > end:
                pytest.fail(f"{folder.name} is not registered in {url}:{said()}", pytrace=False)
            time.sleep(0.2)
        with contextlib.ExitStack() as clients:
            token = os.environ.get("QUEVE_PROJECT_TOKEN", "")
            told = json.loads(ready.read_text())
            queve = Registered(url, told["projects"][0]["id"], clients.enter_context(_client(url, key)),
                               clients.enter_context(_client(url)), clients.enter_context(_client(url, token)) if token else None,
                               calls)
            routed(queve, told["paths"])
            yield queve
    finally:
        process.terminate()
        try:
            process.wait(60)
        except subprocess.TimeoutExpired:
            process.kill()
        if request.session.testsfailed:
            print(f"\n-- {folder.name}, registered in {url}:{said()}")


@pytest.fixture
def queve(request, tmp_path_factory):
    from django.conf import settings

    from . import web
    from .capabilities import manifest_of
    from .connection import Connection
    from .double import INTERNAL, OPENAI, Double

    folder = service_folder(request.path)
    service = folder.name if folder is not None else "service"
    manifest = manifest_of(service) if folder is not None else {}
    double = Double(service, manifest=manifest, project=getattr(settings, "STANDALONE_PROJECT", "0000000001"),
                    person=getattr(settings, "STANDALONE_PERSON", "standalone"),
                    token=getattr(settings, "STANDALONE_TOKEN", "standalone"),
                    key=getattr(settings, "STANDALONE_KEY", "sk-standalone"),
                    credential=getattr(settings, "SERVICES_TOKEN", "") or "double-process",
                    events_key=getattr(settings, "SERVICES_EVENTS_KEY", "") or "double-events")
    connection = Connection(INTERNAL, OPENAI, double.credential, service, manifest=manifest,
                            transport=double.transport, events_key=double.events_key,
                            platform_key=double.platform_key)
    double.connection = connection
    # Its own files, in a folder of this test (files.py).
    from queve_common.objects import FolderStore

    connection.objects = FolderStore(tmp_path_factory.mktemp("objects"))
    web.use(service, connection)
    receiver = web.receiver(service)
    receiver._answered.clear()
    # The features: what the test says (double.feature), or else what queve or the environment say.
    from . import features

    before = features.answer()
    features.use(lambda name: double.features[name] if name in double.features
                 else (before(name) if before is not None else features.from_environment(name)))
    try:
        yield double
    finally:
        features.use(before)
        web.use(service, None)
        receiver._answered.clear()
