"""The protocol of the tunnel of the services (queve_common.link; docs/design/service-link.md): both ends in the same
process, over a channel in memory. The answers in pieces as they are made, a body of 200 MB without the memory growing,
the backpressure of a slow reader, a cut in the middle of a stream, GOAWAY (the streams in course end, the new ones go
elsewhere) and a dead connection found by its PINGs. The link and the listener over a real WebSocket, with reconnection
and rotation: service-link/tests (quick link)."""

from __future__ import annotations

import asyncio
import hashlib
import time
import tracemalloc

import pytest

from queve_common import link
from queve_common.link.protocol import (STREAM_WINDOW, LinkClient, LinkClosed, LinkServer, Reply, Request,
                                        clean_headers, memory_pair)

MB = 1 << 20


def run(coroutine, timeout: float = 60):
    async def bounded():
        return await asyncio.wait_for(coroutine, timeout)
    return asyncio.run(bounded())


async def pair(handler, *, name: str = "test"):
    """A link (client) and a listener (server) joined by a channel in memory."""
    a, b = memory_pair()
    server = LinkServer(b, handler, name=name)
    client = LinkClient(a, name=name)
    await server.start()
    await client.start()
    return client, server


def test_the_address_and_the_credential_of_development():
    assert link.base("summary_queue", "http://service-link:8000") == "http://service-link:8000/s/summary_queue"
    assert link.base("hello", "http://x:1/") == "http://x:1/s/hello"
    for bad in ("", "Hello", "a/b", "../x", "x.y", "a-b"):
        with pytest.raises(ValueError):
            link.base(bad)
    one, other = link.dev_credential("k", "hello"), link.dev_credential("k", "chat")
    assert one.startswith("qlink-") and one != other and len(one) == len("qlink-") + 64
    assert link.dev_credential("k", "hello") == one and link.dev_credential("", "hello") == ""


@pytest.mark.parametrize("path, kind, there", [
    ("/internal/v1/context", link.GOVERNANCE, "/internal/v1/context"),
    ("/internal/v1/default-models", link.GOVERNANCE, "/internal/v1/default-models"),
    ("/internal/v1/identities/ab-12", link.GOVERNANCE, "/internal/v1/identities/ab-12"),
    ("/api/queve/v1", link.GOVERNANCE, "/api/queve/v1"),
    ("/api/queve/v1/projects/p/hello", link.GOVERNANCE, "/api/queve/v1/projects/p/hello"),
    ("/api/openai/v1/chat/completions", link.DOOR, "/v1/chat/completions"),
    ("/internal/agentplugins/v1/api/plugins", link.PEER, "/internal/agentplugins/v1/api/plugins"),
    ("/internal/v1/files/file-1/content", link.GOVERNANCE, "/internal/v1/files/file-1/content"),
    ("/internal/v1/files/file-1/location", link.GOVERNANCE, "/internal/v1/files/file-1/location"),
    # The files are of the core, whatever their format.
    ("/api/openai/v1/files", link.GOVERNANCE, "/api/openai/v1/files"),
    ("/api/openai/v1/uploads/upload_1/parts", link.GOVERNANCE, "/api/openai/v1/uploads/upload_1/parts"),
    ("/api/openai/v1/filesystem", link.DOOR, "/v1/filesystem"),
])
def test_the_way_back_goes_only_to_the_apis_of_the_services(path, kind, there):
    route = link.back_route(path)
    assert (route.kind, route.path) == (kind, there)
    assert route.service == ("agentplugins" if kind == link.PEER else "")


@pytest.mark.parametrize("path", [
    "/internal/v1/decisions", "/internal/v1/models", "/internal/v1/usage", "/internal/v1/links/hello",
    "/internal/v1/identities/a/b", "/internal/v1/context/", "/internal/report", "/internal/prices",
    "/internal/hello/v1/hooks/remaining", "/internal/jobs/metrics", "/internal/health/metrics", "/admin/",
    "/auth/realms/queve", "/v1/chat/completions", "/qwen/v1/chat/completions", "/api/openai/v2", "/api/queveX",
    "/api/queve/v1/../../internal/v1/decisions", "/api/queve/v1/%2E%2E/x", "/api/queve/v1/a%2Fb",
    "/api/queve/v1/a%5cb", "/api/queve/v1//x", "/api/queve/v1/./x", "internal/v1/context", "", "/connect",
    "/internal/v1/files/file-1/of-caller", "/internal/v1/files/file-1", "/internal/v1/files", "/internal/v1/files/a/b/content",
])
def test_the_way_back_refuses_the_rest(path):
    assert link.back_route(path) is None


@pytest.mark.parametrize("path, files", [
    ("/api/openai/v1/files", link.FILE), ("/api/openai/v1/audio/transcriptions", link.FILE), ("/api/queve/v1/jobs", link.FILE),
    ("/api/queve/v1/jobs/j1/files/parts/0.out", link.FILE), ("/api/openai/v1/uploads/upload_1/parts", link.PART),
    ("/api/openai/v1/uploads", ""), ("/api/openai/v1/files/file-1/content", ""), ("/api/openai/v1/images/generations", ""),
    ("/api/queve/v1/jobsX", ""), ("/api/queve/v1/projects/p/jobs", ""), ("/internal/v1/files/file-1/content", ""),
    ("/internal/v1/data-keys", ""), ("/internal/agentplugins/v1/api/plugins", "")])
def test_which_routes_of_the_way_back_may_bring_files(path, files):
    assert link.back_route(path).files == files


def test_what_fails_is_logged_without_what_opens_a_file(caplog):
    """The routes of a service take signed links in their query (?access=)."""
    async def handler(request: Request) -> Reply:
        raise RuntimeError("boom")

    async def main():
        client, _ = await pair(handler)
        return (await client.request("GET", "/audio?access=the-signed-link")).status

    with caplog.at_level("DEBUG"):
        assert run(main()) == 502
    assert "/audio failed" in caplog.text and "the-signed-link" not in caplog.text


def test_the_headers_of_one_connection_do_not_cross():
    headers = clean_headers([("Host", "a"), ("Connection", "keep-alive"), ("Transfer-Encoding", "chunked"),
                             ("TE", "trailers"), ("te", "gzip"), ("X-Thing", "1"), (":path", "/x"), ("Upgrade", "h2c")])
    assert headers == [(b"te", b"trailers"), (b"x-thing", b"1")]


def test_a_request_and_its_answer():
    seen = {}

    async def handler(request: Request) -> Reply:
        seen.update(method=request.method, path=request.path, authority=request.authority,
                    headers=dict(request.headers), body=b"".join([c async for c in request.body]))
        return Reply(201, [("content-type", "text/plain"), ("x-answer", "yes")], b"hello " + seen["body"])

    async def main():
        client, server = await pair(handler)
        response = await client.request("POST", "/hooks/x?a=1", [("Content-Type", "text/plain"), ("Host", "h")],
                                        b"world", authority="services:8000")
        body = await response.read()
        await client.close()
        return response, body

    response, body = run(main())
    assert (response.status, response.header("x-answer"), body) == (201, "yes", b"hello world")
    assert seen["method"] == "POST" and seen["path"] == "/hooks/x?a=1" and seen["authority"] == "services:8000"
    assert seen["headers"]["content-type"] == "text/plain" and "host" not in seen["headers"]


def test_a_request_without_body_and_an_empty_answer():
    async def handler(request: Request) -> Reply:
        assert not request.has_body and [c async for c in request.body] == []
        return Reply(204)

    async def main():
        client, _ = await pair(handler)
        response = await client.request("GET", "/")
        return response.status, await response.read()

    assert run(main()) == (204, b"")


def test_the_pieces_of_an_answer_arrive_as_they_are_made():
    """A model that is served, a summary in Server-Sent Events: each piece reaches the link when the service writes it,
    not at the end."""
    async def handler(request: Request) -> Reply:
        async def pieces():
            for n in range(5):
                yield f"data: {n}\n\n".encode()
                await asyncio.sleep(0.1)
        return Reply(200, [("content-type", "text/event-stream")], pieces())

    async def main():
        client, _ = await pair(handler)
        response = await client.request("GET", "/stream")
        start, arrivals = time.monotonic(), []
        async for chunk in response:
            arrivals.append((round(time.monotonic() - start, 2), chunk))
        return arrivals

    arrivals = run(main())
    assert [c for _, c in arrivals] == [f"data: {n}\n\n".encode() for n in range(5)]
    assert arrivals[0][0] < 0.08 and arrivals[-1][0] >= 0.35


def test_several_streams_at_once_on_one_connection():
    async def handler(request: Request) -> Reply:
        await asyncio.sleep(0.2)
        return Reply(200, [], request.path.encode())

    async def main():
        client, _ = await pair(handler)
        start = time.monotonic()

        async def one(n):
            return await (await client.request("GET", f"/{n}")).read()
        bodies = await asyncio.gather(*(one(n) for n in range(20)))
        return bodies, time.monotonic() - start

    bodies, elapsed = run(main())
    assert bodies == [f"/{n}".encode() for n in range(20)] and elapsed < 1.5


def big_body(size: int, piece: int = 256 * 1024):
    block = bytes(range(256)) * (piece // 256)

    async def body():
        sent = 0
        while sent < size:
            n = min(piece, size - sent)
            yield block if n == piece else block[:n]
            sent += n
    return body


def test_a_body_of_200_mb_each_way_without_the_memory_growing():
    """The uploads of the documents, and a large answer: by pieces with the flow control of HTTP/2, so that neither end
    keeps the body (the windows bound what is in flight: STREAM_WINDOW per stream)."""
    size = 200 * MB
    expected = hashlib.sha256()
    block = bytes(range(256)) * 1024
    for _ in range(size // len(block)):
        expected.update(block)

    async def handler(request: Request) -> Reply:
        digest, total = hashlib.sha256(), 0
        async for chunk in request.body:
            digest.update(chunk)
            total += len(chunk)
        if request.path == "/upload":
            return Reply(200, [], f"{total} {digest.hexdigest()}".encode())
        return Reply(200, [("content-length", str(size))], big_body(size)())

    async def main():
        client, _ = await pair(handler)
        tracemalloc.start()
        try:
            uploaded = await (await client.request("POST", "/upload", [], big_body(size)())).read()
            digest, total = hashlib.sha256(), 0
            async for chunk in await client.request("GET", "/download"):
                digest.update(chunk)
                total += len(chunk)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        return uploaded, total, digest.hexdigest(), peak

    uploaded, total, digest, peak = run(main(), timeout=600)
    assert uploaded == f"{size} {expected.hexdigest()}".encode()
    assert (total, digest) == (size, expected.hexdigest())
    assert peak < 24 * MB, f"the memory grew to {peak / MB:.1f} MB"


def test_a_slow_reader_holds_back_the_writer():
    """Backpressure: the listener writes only what the link has read plus the windows, not the whole answer."""
    produced = 0

    async def handler(request: Request) -> Reply:
        async def body():
            nonlocal produced
            for _ in range(64):
                produced += 256 * 1024
                yield b"x" * (256 * 1024)
        return Reply(200, [], body())

    async def main():
        client, _ = await pair(handler)
        response = await client.request("GET", "/")
        iterator = response.__aiter__()
        first = await iterator.__anext__()
        await asyncio.sleep(0.5)               # the reader stops: the writer waits for its window
        held = produced
        rest = len(first) + sum([len(c) async for c in iterator])
        return held, rest

    held, rest = run(main())
    assert rest == 64 * 256 * 1024
    assert held <= STREAM_WINDOW + 3 * 256 * 1024


def test_a_cut_in_the_middle_of_a_stream():
    """The WebSocket drops while an answer is on its way: the link sees an error, not a short body taken as whole, and
    the handler of the listener is cancelled (the service stops making it)."""
    cancelled = asyncio.Event()

    async def handler(request: Request) -> Reply:
        async def body():
            try:
                for n in range(100):
                    yield b"piece %d\n" % n
                    await asyncio.sleep(0.05)
            except asyncio.CancelledError:
                cancelled.set()
                raise
        return Reply(200, [], body())

    async def main():
        client, server = await pair(handler)
        response = await client.request("GET", "/")
        got = []
        with pytest.raises(LinkClosed):
            async for chunk in response:
                got.append(chunk)
                if len(got) == 3:
                    await server.channel.close()          # the drop
        await asyncio.wait_for(cancelled.wait(), 5)
        await asyncio.wait_for(client.wait_closed(), 5)
        with pytest.raises(LinkClosed) as refused:
            await client.request("GET", "/")
        return got, refused.value.retryable

    got, retryable = run(main())
    assert len(got) == 3 and retryable


def test_the_link_abandons_an_answer_and_the_listener_stops_it():
    stopped = asyncio.Event()

    async def handler(request: Request) -> Reply:
        async def body():
            try:
                while True:
                    yield b"x" * 1000
                    await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                stopped.set()
                raise
        return Reply(200, [], body())

    async def main():
        client, server = await pair(handler)
        response = await client.request("GET", "/")
        async for _ in response:
            break
        await response.aclose()
        await asyncio.wait_for(stopped.wait(), 5)
        # The connection is still good.
        await asyncio.sleep(0.05)
        return server.active, client.active, (await client.request("GET", "/")).status

    assert run(main()) == (0, 0, 200)


def test_an_answer_that_does_not_wait_for_the_whole_body():
    async def handler(request: Request) -> Reply:
        return Reply(413, [], b"too large")

    async def main():
        client, _ = await pair(handler)
        response = await client.request("POST", "/", [], big_body(50 * MB)())
        body = await response.read()
        await asyncio.sleep(0.1)
        return response.status, body, client.active, (await client.request("GET", "/")).status

    assert run(main()) == (413, b"too large", 0, 413)


def test_goaway_from_the_link_lets_the_streams_in_course_end():
    """The rotation of a tunnel (docs/design/service-link.md, 3.4): the link sends GOAWAY; what is in course ends on
    this connection, no new request goes on it, and the listener learns that it has to open another one."""
    async def handler(request: Request) -> Reply:
        async def body():
            for n in range(5):
                yield b"%d" % n
                await asyncio.sleep(0.05)
        return Reply(200, [], body())

    async def main():
        client, server = await pair(handler)
        response = await client.request("GET", "/")
        await client.goaway()
        await asyncio.wait_for(server.goaway_received.wait(), 5)
        with pytest.raises(LinkClosed) as refused:
            await client.request("GET", "/other")
        body = await response.read()
        await client.drain(5)
        return body, refused.value.retryable, server.lost

    body, retryable, lost = run(main())
    assert body == b"01234" and retryable
    assert lost


def test_goaway_from_the_listener_refuses_what_it_did_not_take():
    """The listener stops (its relay): its GOAWAY says the last stream it took; the link sends nothing new there, and
    what it had sent after is refused as retryable, for another tunnel."""
    release = asyncio.Event()

    async def handler(request: Request) -> Reply:
        await release.wait()
        return Reply(200, [], request.path.encode())

    async def main():
        client, server = await pair(handler)
        first = asyncio.create_task(client.request("GET", "/first"))
        await asyncio.sleep(0.05)
        await server.goaway()
        await asyncio.wait_for(client.goaway_received.wait(), 5)
        with pytest.raises(LinkClosed) as refused:
            await client.request("GET", "/second")
        release.set()
        body = await (await first).read()
        return body, refused.value.retryable

    assert run(main()) == (b"/first", True)


def test_a_dead_connection_is_found_by_its_pings():
    async def handler(request: Request) -> Reply:
        return Reply(200)

    async def main():
        client, server = await pair(handler)
        server._reader.cancel()                 # the listener hangs: it reads nothing, answers nothing
        start = time.monotonic()
        await asyncio.wait_for(client.keepalive(every=0.1, misses=2), 5)
        return client.lost, time.monotonic() - start

    lost, elapsed = run(main())
    assert lost and elapsed < 1


def test_the_listener_finds_a_link_that_went_silent():
    async def handler(request: Request) -> Reply:
        return Reply(200)

    async def main():
        client, server = await pair(handler)
        await asyncio.wait_for(server.watch_idle(0.3), 5)
        return server.lost

    assert run(main())


def test_a_failing_handler_is_a_502_and_the_connection_goes_on():
    async def handler(request: Request) -> Reply:
        if request.path == "/fail":
            raise RuntimeError("boom")
        return Reply(200, [], b"ok")

    async def main():
        client, _ = await pair(handler)
        failed = await client.request("GET", "/fail")
        return failed.status, await failed.read(), await (await client.request("GET", "/")).read()

    status, body, after = run(main())
    assert status == 502 and b"RuntimeError" in body and after == b"ok"


def test_a_body_that_comes_with_its_headers_in_one_message_reaches_the_handler():
    """A small body may come in the same message of the WebSocket as its headers and the end of its stream, so that the
    whole stream has ended before its handler starts: the handler must still get the body (it did not: has_body was
    taken when the handler started, and a call back of queve reached the service without its body)."""
    import h2.config
    import h2.connection
    import h2.events

    async def main():
        seen = []

        async def handler(request: Request) -> Reply:
            seen.append((request.has_body, b"".join([chunk async for chunk in request.body])))
            return Reply(200, [], b"ok")

        near, far = memory_pair()
        server = LinkServer(far, handler)
        await server.start()
        client = h2.connection.H2Connection(h2.config.H2Configuration(client_side=True, header_encoding=None))
        client.initiate_connection()
        client.send_headers(1, [(b":method", b"POST"), (b":scheme", b"http"), (b":authority", b"s"),
                                (b":path", b"/hooks/remaining"), (b"content-length", b"16")])
        client.send_data(1, b'{"project": "p"}', end_stream=True)
        await near.send(client.data_to_send())          # all of it, one message
        status = None
        while status is None:
            data = await near.receive()
            assert data is not None
            for event in client.receive_data(data):
                if isinstance(event, h2.events.ResponseReceived):
                    status = dict(event.headers)[b":status"]
            if client.data_to_send():
                await near.send(client.data_to_send())
        await server.close()
        return status, seen

    status, seen = run(main())
    assert status == b"200" and seen == [(True, b'{"project": "p"}')]
