"""The listener of the tunnel (queve_service.link; docs/service-development-guide.md, «El escuchador»): what it passes
to the process of the service and what it gives back, with the link of the tests (a LinkClient over a channel in
memory) and a service on a local port. The listener and the link of queve over real sockets, with reconnection and
rotation: service-link/tests (quick link)."""

from __future__ import annotations

import asyncio

import aiohttp
import pytest
import yarl
from aiohttp import web
from queve_common.link.protocol import LinkClient, LinkServer, memory_pair

from queve_service.link import Listener, main, ssl_context

SEEN = web.AppKey("seen", list)


def run(coroutine, timeout: float = 30):
    async def bounded():
        return await asyncio.wait_for(coroutine, timeout)
    return asyncio.run(bounded())


async def with_service(test):
    application = web.Application()
    application[SEEN] = []

    async def echo(request):
        application[SEEN].append((request.method, request.raw_path, request.host, dict(request.headers),
                                  await request.read()))
        return web.Response(status=207, body=b"\x1f\x8b-not-really-gzip", headers={
            "Content-Encoding": "gzip", "X-Answer": "1", "Set-Cookie": "a=b"})

    application.router.add_route("*", "/{tail:.*}", echo)
    runner = web.AppRunner(application)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    host, port = runner.addresses[0][:2]
    listener = Listener("https://queve.example", "hello", "qlink-x", f"http://{host}:{port}")
    await listener.start()
    near, far = memory_pair()
    server = LinkServer(far, listener._handle)
    client = LinkClient(near)
    await server.start()
    await client.start()
    try:
        return await test(client, application[SEEN])
    finally:
        await client.close()
        await listener.stop()
        await runner.cleanup()


def test_the_request_reaches_the_service_as_it_came_and_the_answer_comes_back_as_it_went():
    async def test(client, seen):
        response = await client.request(
            "POST", "/hooks/x%2Fy?a=%2F", [("cookie", "a=1"), ("cookie", "b=2"), ("x-queve-delivery", "d1"),
                                          ("content-type", "application/json")],
            b'{"x": 1}', authority="services:8000")
        return response.status, response.headers, await response.read(), seen[0]

    status, headers, body, (method, path, host, sent, received) = run(with_service(test))
    assert (method, path, host, received) == ("POST", "/hooks/x%2Fy?a=%2F", "services:8000", b'{"x": 1}')
    assert sent["Cookie"] == "a=1; b=2" and sent["x-queve-delivery"] == "d1"
    assert "User-Agent" not in sent and "Accept-Encoding" not in sent
    # The bytes as the service gave them: not decompressed, with its headers.
    assert status == 207 and body == b"\x1f\x8b-not-really-gzip"
    assert ("content-encoding", "gzip") in headers and ("x-answer", "1") in headers and ("set-cookie", "a=b") in headers


def test_the_address_of_queve_and_its_certificate():
    assert Listener("https://q.example/", "hello", "c").url == "wss://q.example/link/v1/connect"
    assert Listener("http://localhost:8080", "hello", "c").url == "ws://localhost:8080/link/v1/connect"
    assert ssl_context(insecure=True) is False and ssl_context() is None
    with pytest.raises(ValueError):
        Listener("https://q.example", "Not a name", "c")
    rotating = iter(["one", "two"])
    assert Listener("https://q.example", "hello", lambda: next(rotating)).credential() == "one"


def test_the_command_line_needs_queve(monkeypatch, capsys):
    monkeypatch.delenv("QUEVE_URL", raising=False)
    with pytest.raises(SystemExit):
        main(["--service", "hello"])
    assert "--queve" in capsys.readouterr().err


def test_the_way_back_passes_what_the_service_asks_to_the_link_of_queve_with_the_credential_of_the_tunnel():
    """--back: the local address of the service for queve. Each request, as it came, to <queve>/link/v1/<its path>,
    with the name and the credential of the tunnel, and without what says where it comes from (the link checks it all
    again: service-link/tests/test_back.py)."""
    async def main():
        queve = web.Application()
        queve[SEEN] = []

        async def link_back(request):
            queve[SEEN].append((request.method, request.raw_path, dict(request.headers), await request.read()))
            if request.path.endswith("/stream"):
                response = web.StreamResponse(status=200, headers={"Content-Type": "text/event-stream"})
                await response.prepare(request)
                for n in range(2):
                    await response.write(f"data: {n}\n\n".encode())
                await response.write_eof()
                return response
            return web.json_response({"error": {"code": "not_allowed"}}, status=403)

        queve.router.add_route("*", "/link/v1/{tail:.*}", link_back)
        runner = web.AppRunner(queve)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        host, port = runner.addresses[0][:2]
        credential = ["qlink-one"]
        listener = Listener(f"http://{host}:{port}", "hello", lambda: credential[0], "http://127.0.0.1:9",
                            back="127.0.0.1:0", max_delay=60)
        await listener.start()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(yarl.URL(listener.back_url + "/api/openai/v1/stream?a=%2F", encoded=True), json={"x": 1}, headers={
                        "Authorization": "Bearer person", "X-Forwarded-For": "6.6.6.6",
                        "X-Queve-Link-Service": "chat", "X-Queve-Link-Credential": "qlink-forged"}) as answer:
                    streamed = answer.status, await answer.read()
                credential[0] = "qlink-two"
                async with session.get(listener.back_url + "/internal/v1/decisions") as answer:
                    refused = answer.status, await answer.json()
            return streamed, refused, queve[SEEN]
        finally:
            await listener.stop()
            await runner.cleanup()

    streamed, refused, seen = run(main())
    seen = [s for s in seen if s[1] != "/link/v1/connect"]        # the tunnel, which this queve does not open
    assert streamed == (200, b"data: 0\n\ndata: 1\n\n")
    # What queve refuses, as it says it.
    assert refused == (403, {"error": {"code": "not_allowed"}})
    method, path, headers, body = seen[0]
    assert (method, path, body) == ("POST", "/link/v1/api/openai/v1/stream?a=%2F", b'{"x": 1}')
    assert headers["X-Queve-Link-Service"] == "hello" and headers["X-Queve-Link-Credential"] == "qlink-one"
    assert headers["Authorization"] == "Bearer person" and "X-Forwarded-For" not in headers
    # The credential is read again for each request (rotating it is writing its file).
    assert seen[1][2]["X-Queve-Link-Credential"] == "qlink-two"


def test_the_command_line_of_the_way_back(monkeypatch):
    made = {}

    class Stop(Exception):
        pass

    def fake(*args, **kwargs):
        made.update(kwargs)
        raise Stop

    monkeypatch.setattr("queve_service.link.Listener", fake)
    with pytest.raises(Stop):
        main(["--queve", "https://q.example", "--service", "hello", "--back", "127.0.0.1:8001"])
    assert made["back"] == "127.0.0.1:8001"
