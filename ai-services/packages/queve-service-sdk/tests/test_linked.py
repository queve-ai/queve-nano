"""A service of this machine in a queve that is running, with one command (queve_service.standalone.linked;
scripts/service-dev.sh run --link): a small service of the test, its process and its tunnel, and a queve of the test on a local
port, with the routes of the registration and the link. Against a real one: the tests marked `registered` of the services of
the tutorial (scripts/test.sh against-queve --registered)."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import tomllib

import httpx
import pytest
from aiohttp import web
from queve_common.link import MANIFEST_HEADER, SUBPROTOCOL, manifest_digest
from queve_common.link.protocol import LinkClient, WebSocketChannel

from queve_service import testing
from queve_service.standalone import linked

CREDENTIAL = "qreg-of-the-test"
ENVIRONMENT = {"QUEVE_PROCESS": "reg-tiny", "QUEVE_PROCESS_TOKEN": "the-process", "QUEVE_SERVICES_EVENTS_KEY": "the-events"}
MANIFEST = """manifest = 1
contract = "1.0"
[[service]]
id = "tiny"
name = "Tiny"
[[page]]
path = "tiny/"
element = "queve-tiny"
script = "tiny/page.js"
[[page]]
path = "tiny/{id}/"
element = "queve-tiny"
script = "tiny/page.js"
[[route]]
name = "api"
paths = ["/api/queve/v1/tiny"]
"""
SERVICE = '''import os
from django.conf import settings
from django.http import JsonResponse
from django.urls import path
from queve_service import Service
service = Service("tiny")
def view(request):
    return JsonResponse({"host": request.get_host(), "governance": settings.GOVERNANCE_URL, "openai": settings.QUEVE_OPENAI_URL,
                         "token": settings.PROCESS_TOKEN, "events": settings.SERVICES_EVENTS_KEY, "debug": settings.DEBUG,
                         "credential": os.environ.get("QUEVE_ENROLMENT", "")})
urlpatterns = [path("api/queve/v1/tiny", view), *service.hook_urls()]
'''


class Queve:
    """The routes of a queve that this uses: what it was asked, and what it answers."""

    def __init__(self):
        self.asked, self.client, self.manifest, self.refusals = [], None, None, []
        self.digests = []                       # of the manifest of each tunnel
        self.opened = asyncio.Event()

    async def start(self):
        application = web.Application()
        application.router.add_route("*", "/api/queve/v1/admin/services/{name}", self.services)
        application.router.add_get("/link/v1/connect", self.connect)
        self.runner = web.AppRunner(application, shutdown_timeout=1)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", 0).start()
        self.url = "http://%s:%s" % self.runner.addresses[0][:2]
        return self

    async def services(self, request):
        assert request.headers["Authorization"] == f"Bearer {CREDENTIAL}"
        body = await request.json() if request.method == "PUT" else None
        self.asked.append((request.method, request.match_info["name"], body))
        if request.method == "DELETE":
            return web.json_response({"removed": True})
        if request.method == "PUT":
            if self.refusals:
                status, code, message = self.refusals.pop(0)
                return web.json_response({"error": {"code": code, "message": message}}, status=status)
            self.manifest = tomllib.loads(body["manifest"])
        return web.json_response({"state": "active" if self.client else "asleep", "environment": ENVIRONMENT,
                                  "projects": [{"id": "0000000042", "name": "El de pruebas"}]})

    async def connect(self, request):
        ws = web.WebSocketResponse(protocols=(SUBPROTOCOL,), max_msg_size=0)
        assert request.headers["Authorization"] == f"Bearer {CREDENTIAL}"
        self.digests.append(request.headers[MANIFEST_HEADER])
        await ws.prepare(request)
        self.client = LinkClient(WebSocketChannel(ws))
        await self.client.start()
        self.opened.set()
        await self.client.wait_closed()
        return ws

    async def ask(self, method, path, body=None):
        answer = await self.client.request(method, path, [("content-type", "application/json"), ("content-length", str(len(body or b"")))], body, authority="service-link")
        return answer.status, await answer.read()


@pytest.fixture
def folder(tmp_path):
    found = tmp_path / "tiny"
    (found / "static" / "tiny").mkdir(parents=True)
    (found / "__init__.py").write_text("")
    (found / "urls.py").write_text(SERVICE)
    (found / "queve-service.toml").write_text(MANIFEST)
    (found / "static" / "tiny" / "page.js").write_text("export default 1")
    return found


async def started(queve, folder, *more, env=None):
    given = {**os.environ, "QUEVE_ENROLMENT": CREDENTIAL, "PYTHONPATH": str(folder.parent),
             "STANDALONE_DB": str(folder.parent / "db.sqlite3"), **(env or {})}
    return await asyncio.create_subprocess_exec(
        sys.executable, "-m", "queve_service.standalone.linked", str(folder), "--queve", queve.url, "--noreload", *more,
        env=given, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)


def run(test, timeout=60):
    async def bounded():
        queve = await Queve().start()
        try:
            return await asyncio.wait_for(test(queve), timeout)
        finally:
            await queve.runner.cleanup()
    return asyncio.run(bounded())


async def until(what, seconds=20):
    for _ in range(int(seconds * 20)):
        if found := what():
            return found
        await asyncio.sleep(0.05)
    raise AssertionError(what)


def test_the_service_is_registered_reached_by_its_tunnel_and_taken_out_at_the_end(folder, tmp_path):
    async def test(queve):
        ready, calls = tmp_path / "ready.json", tmp_path / "calls.jsonl"
        process = await started(queve, folder, "--ready", str(ready), "--calls", str(calls), "--project", "0000000042")
        try:
            await until(ready.exists)
            status, body = await queve.ask("GET", "/api/queve/v1/tiny")
            page = await queve.ask("GET", "/static/tiny/page.js")
            event = await queve.ask("POST", "/internal/tiny/v1/hooks/events", b'{"type": "member.added", "data": {"secret": 1}}')
            suelta = await queve.ask("GET", "/p/0000000001/tiny/")
        finally:
            process.send_signal(signal.SIGINT)
        out = (await process.communicate())[0].decode()
        return status, json.loads(body), page, event, suelta, out, process.returncode, json.loads(ready.read_text()), calls.read_text(), queve

    status, seen, page, event, suelta, out, code, ready, calls, queve = run(test)
    assert status == 200 and code == 0, out
    # The process: queve is the way back of its own tunnel, with what the registration gave, and without the credential.
    assert seen["host"] == "service-link" and seen["debug"] is False and seen["credential"] == ""
    assert seen["governance"].startswith("http://127.0.0.1:") and seen["openai"] == seen["governance"] + "/api/openai/v1"
    assert (seen["token"], seen["events"]) == ("the-process", "the-events")
    assert page == (200, b"export default 1")          # the script of its page, which its process serves
    assert event[0] == 403                             # not from queve: without the credential of its calls back
    assert suelta[0] == 404                            # the page of the service alone, with its token, is not there
    # Registered with its manifest and its projects, and at the end no longer.
    assert [a[:2] for a in queve.asked if a[0] != "GET"] == [("PUT", "tiny"), ("DELETE", "tiny")]
    assert queve.asked[0][2]["manifest"] == MANIFEST and queve.asked[0][2]["projects"] == ["0000000042"]
    # It says where to look, and never the credentials.
    assert f"{queve.url}/p/0000000042/tiny/" in out and f"{queve.url}/api/queve/v1/tiny" in out and "El de pruebas" in out
    assert "{id}" not in out
    assert not [s for s in (CREDENTIAL, "the-process", "the-events") if s in out or s in calls]
    assert ready["projects"] == [{"id": "0000000042", "name": "El de pruebas"}] and ready["paths"] == ["/api/queve/v1/tiny"]
    # What queve sent it, without its content.
    found = [json.loads(line) for line in calls.splitlines()]
    assert {"method": "POST", "path": "/internal/tiny/v1/hooks/events", "status": 403, "event": "member.added"} in found
    assert "secret" not in calls


def test_the_tests_against_a_queve_wait_until_its_proxy_has_the_routes(tmp_path):
    """The proxy reads them some seconds after the registration (testing.py, routed): a connection cut by its reload and the 404
    of an address of nobody are not the service."""
    calls, asked = tmp_path / "calls.jsonl", []

    def proxy(request):
        asked.append(request.url.path)
        if len(asked) == 1:
            raise httpx.ReadError("the reload")
        if len(asked) == 2:
            return httpx.Response(404)
        calls.write_text(json.dumps({"method": "GET", "path": request.url.path, "status": 405}) + "\n")
        return httpx.Response(405)

    client = httpx.Client(base_url="https://queve", transport=httpx.MockTransport(proxy))
    queve = testing.Registered("https://queve", "0000000042", client, client, None, calls)
    testing.routed(queve, ["/api/queve/v1/tiny/{id}", "/api/queve/v1/tiny"])
    assert asked == ["/api/queve/v1/tiny"] * 3
    testing.routed(queve, [])                # a service that nobody reaches by the proxy
    assert len(asked) == 3


def test_the_manifest_registered_again_when_it_changes_and_what_queve_refuses_said(folder, tmp_path):
    async def test(queve):
        ready = tmp_path / "ready.json"
        process = await started(queve, folder, "--ready", str(ready))
        try:
            await until(ready.exists)
            queve.refusals = [(409, "not_yours", "Ese precio es de otro.")]
            (folder / "queve-service.toml").write_text(MANIFEST.replace('"Tiny"', '"Tiny two"'))
            await until(lambda: [a[0] for a in queve.asked].count("PUT") == 2)
            (folder / "queve-service.toml").write_text(MANIFEST.replace('"Tiny"', '"Tiny three"'))
            await until(lambda: queve.manifest["service"][0]["name"] == "Tiny three")
            # Its tunnels, with the new one: queve cuts those of the one before.
            await until(lambda: queve.digests[-1] == manifest_digest(queve.manifest) != queve.digests[0])

            async def answers():
                try:
                    return (await queve.ask("GET", "/api/queve/v1/tiny"))[0]
                except Exception:  # noqa: BLE001 - its process is starting again
                    return 0
            for _ in range(100):
                if await answers() == 200:
                    break
                await asyncio.sleep(0.1)
            assert await answers() == 200
        finally:
            process.terminate()
        return (await process.communicate())[0].decode(), process.returncode

    out, code = run(test)
    assert code == 0 and "Ese precio es de otro." in out and "not_yours" in out


def test_a_refused_registration_ends_it_and_a_name_that_is_taken_can_be_waited_for(folder, tmp_path):
    async def refused(queve):
        queve.refusals = [(409, "not_hot", "Pide una función activable.")]
        process = await started(queve, folder)
        return (await process.communicate())[0].decode(), process.returncode, queve.asked

    out, code, asked = run(refused)
    assert code == 1 and "Pide una función activable." in out and [a[0] for a in asked] == ["PUT"]     # nothing to take out

    async def taken(queve):
        queve.refusals = [(409, "name_taken", "«tiny» ya está dado de alta de otra forma.")] * 2
        ready = tmp_path / "ready.json"
        process = await started(queve, folder, "--ready", str(ready), "--wait", "60")
        await until(ready.exists, 30)
        process.terminate()
        return (await process.communicate())[0].decode(), [a[0] for a in queve.asked if a[0] != "GET"]

    out, asked = run(taken)
    assert asked == ["PUT", "PUT", "PUT", "DELETE"] and out.count("ya está dado de alta") == 1


def test_a_service_that_does_not_start_is_said_and_taken_out(folder):
    async def test(queve):
        (folder / "urls.py").write_text("raise RuntimeError('broken on purpose')")
        process = await started(queve, folder)
        return (await process.communicate())[0].decode(), process.returncode, [a[0] for a in queve.asked if a[0] != "GET"]

    out, code, asked = run(test)
    assert code == 1 and "broken on purpose" in out and asked == ["PUT", "DELETE"]


def test_keep_leaves_it_registered(folder, tmp_path):
    async def test(queve):
        ready = tmp_path / "ready.json"
        process = await started(queve, folder, "--keep", "--ready", str(ready))
        await until(ready.exists)
        process.terminate()
        await process.communicate()
        return [a[0] for a in queve.asked if a[0] != "GET"]

    assert run(test) == ["PUT"]


def test_where_its_credential_is(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("QUEVE_ENROLMENT", raising=False)
    with pytest.raises(linked.Problem, match="enrolment-tiny"):
        linked.credential_of("tiny")
    found = tmp_path / ".config" / "queve" / "enrolment-tiny"
    found.parent.mkdir(parents=True)
    found.write_text("qreg-x\n")
    found.chmod(0o644)
    with pytest.raises(linked.Problem, match="600"):
        linked.credential_of("tiny")
    found.chmod(0o600)
    assert linked.credential_of("tiny")() == "qreg-x"
    found.write_text("qreg-y")                          # rotated: the next connection takes it
    assert linked.credential_of("tiny")() == "qreg-y"
    other = tmp_path / "other"
    other.write_text("sk-a-key")
    other.chmod(0o600)
    with pytest.raises(linked.Problem, match="qreg-"):
        linked.credential_of("tiny", str(other))
    monkeypatch.setenv("QUEVE_ENROLMENT", "qreg-z")
    assert linked.credential_of("tiny")() == "qreg-z"
