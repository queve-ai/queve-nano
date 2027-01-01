"""The protocol of the tunnel of the services (docs/design/service-link.md, 3): HTTP/2 with the roles reversed over a
WebSocket. The listener of a service opens the WebSocket; inside it the link of queve is the HTTP/2 client and the
listener the server, so that every request that queve sends to the service is a stream, with its headers, its body in
pieces and its flow control, without inventing a protocol. h2 (no I/O) does HTTP/2; this module moves its bytes over
a Channel (a WebSocket, or a pair in memory for the tests) and gives each end what it needs:

- LinkClient (the link): request(), a stream per request, with the body of the request sent while the answer arrives;
- LinkServer (the listener): a handler per stream, whose answer goes back in pieces as it is made.

What both share (Connection):

- **Flow control and backpressure.** A received piece is acknowledged to the peer (WINDOW_UPDATE) only when whoever
  reads the body takes it, and a piece is sent only when the window of the peer lets it: neither end keeps a whole body
  in memory, and a slow reader slows down the writer at the other end of the tunnel, and whoever feeds it.
- **GOAWAY, for a draining without cuts.** h2 closes its connection when it sends or receives a GOAWAY (its state
  machine goes to CLOSED and refuses the streams in course), so this module sends and takes the GOAWAY frames itself,
  outside h2: every message of the WebSocket carries whole frames (what h2 gives to send, or a GOAWAY), and the frames
  of each message received are looked at before passing them to h2. A GOAWAY without error means «no new streams here»:
  the streams in course go on until they end, and the side that received it opens another connection; one with an
  error is a cut.
- **The life of the connection.** The client sends a PING every so often and takes the connection as dead after some
  without an answer (keepalive); the server, after some time without receiving anything (watch_idle).

Every message of the channel is a bytes object of whole frames; the only exception, the preface of the client, at the
start of its first message.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import time
from collections.abc import AsyncIterable, AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol

import h2.config
import h2.connection
import h2.events
import h2.exceptions
import h2.settings
from h2.errors import ErrorCodes
from h2.settings import SettingCodes
from hyperframe.frame import GoAwayFrame

log = logging.getLogger("queve.link")
# At the level of debug it writes every header: the credentials, and the signed links in the path.
logging.getLogger("hpack").setLevel(logging.INFO)

PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
GOAWAY = 0x7
# The windows of the flow control: what a stream, and the whole connection, may have received and not yet read. They
# bound the memory of each end: a stream never keeps more than STREAM_WINDOW of a body that its reader has not taken.
STREAM_WINDOW = 1 << 20
CONNECTION_WINDOW = 1 << 22
FRAME_SIZE = 1 << 16
MAX_STREAMS = 256
# The largest message of the WebSocket that an end accepts: whole frames, at most what the windows let send at once.
MAX_MESSAGE = CONNECTION_WINDOW + (1 << 20)
# The headers of one connection, not of the request (RFC 9110, 7.6.1), which HTTP/2 forbids (RFC 9113, 8.2.2), and
# Host, which is its :authority.
HOP_HEADERS = frozenset({"connection", "keep-alive", "proxy-connection", "proxy-authenticate", "proxy-authorization",
                         "te", "trailer", "transfer-encoding", "upgrade", "host"})


class LinkClosed(ConnectionError):
    """The connection, or the stream, is gone. `retryable`: the peer did not take the request (a GOAWAY that leaves it
    out, a stream refused), so it may go to another connection if its body was not sent yet."""

    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class Channel(Protocol):
    """What carries the bytes of the connection: each send(), one message of whole frames; receive() gives None once
    it is closed."""

    async def send(self, data: bytes) -> None: ...

    async def receive(self) -> bytes | None: ...

    async def close(self) -> None: ...


class WebSocketChannel:
    """A WebSocket of aiohttp (that of the server, web.WebSocketResponse, or that of the client), by what both have:
    each message of the connection, a binary message. Anything else (a text, a close) ends it."""

    def __init__(self, ws):
        self.ws = ws

    async def send(self, data: bytes) -> None:
        try:
            await self.ws.send_bytes(data)
        except Exception as e:    # closed while sending (ConnectionResetError, RuntimeError of aiohttp)
            raise LinkClosed(f"the WebSocket is closed: {e}") from e

    async def receive(self) -> bytes | None:
        while True:
            message = await self.ws.receive()
            kind = getattr(message.type, "name", str(message.type))
            if kind == "BINARY":
                return message.data
            if kind in ("PING", "PONG"):
                continue
            return None

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            await self.ws.close()


class _MemoryChannel:
    def __init__(self, inbox: asyncio.Queue, outbox: asyncio.Queue):
        self.inbox, self.outbox, self.closed = inbox, outbox, False

    async def send(self, data: bytes) -> None:
        if self.closed:
            raise LinkClosed("the channel is closed")
        await self.outbox.put(bytes(data))

    async def receive(self) -> bytes | None:
        if self.closed:
            return None
        data = await self.inbox.get()
        if data is None:
            self.closed = True
        return data

    async def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.outbox.put_nowait(None)
            self.inbox.put_nowait(None)


def memory_pair() -> tuple[Channel, Channel]:
    """Two ends of a channel in memory (the tests: both sides of the tunnel in the same process). Closing either one is
    a cut for both, as a dropped WebSocket."""
    a, b = asyncio.Queue(), asyncio.Queue()
    return _MemoryChannel(a, b), _MemoryChannel(b, a)


def without_query(path: str) -> str:
    """A path as it goes to a log: its query may have what opens a file (a signed link: ?access=)."""
    return path.partition("?")[0]


def clean_headers(headers) -> list[tuple[bytes, bytes]]:
    """The headers of a request or an answer of HTTP/1.1 as HTTP/2 takes them: names in lower case, without those of the
    connection (HOP_HEADERS; `te: trailers` is the only one allowed) nor pseudo-headers."""
    out = []
    for name, value in headers:
        name = (name.decode("latin-1") if isinstance(name, bytes) else name).lower()
        value = value.decode("latin-1") if isinstance(value, bytes) else str(value)
        if name.startswith(":") or (name in HOP_HEADERS and not (name == "te" and value.strip() == "trailers")):
            continue
        out.append((name.encode("latin-1"), value.encode("latin-1")))
    return out


def _text(headers) -> list[tuple[str, str]]:
    return [(n.decode("latin-1"), v.decode("latin-1")) for n, v in headers]


_END = object()


@dataclass(eq=False)
class _Stream:
    id: int
    chunks: asyncio.Queue = field(default_factory=asyncio.Queue)    # (data, flow-controlled length), _END or an error
    window: asyncio.Event = field(default_factory=asyncio.Event)
    headers: asyncio.Future | None = None
    remote_ended: bool = False
    closed: bool = False
    error: BaseException | None = None
    task: asyncio.Task | None = None          # the server: the handler; the client: the sender of the body
    body_started: bool = False
    has_body: bool = True                     # the server: its request has a body (its HEADERS did not end it)


class Connection:
    """What both ends share: the h2 connection over its channel, the reading of the channel, the streams and their
    bodies with their flow control, GOAWAY and the life of the connection."""

    def __init__(self, channel: Channel, *, client: bool, name: str = "", window: int = STREAM_WINDOW):
        config = h2.config.H2Configuration(client_side=client, header_encoding=None)
        self.h2 = h2.connection.H2Connection(config)
        self.h2.local_settings = h2.settings.Settings(client=client, initial_values={
            SettingCodes.INITIAL_WINDOW_SIZE: window,
            SettingCodes.MAX_FRAME_SIZE: FRAME_SIZE,
            SettingCodes.MAX_CONCURRENT_STREAMS: MAX_STREAMS,
            **({SettingCodes.ENABLE_PUSH: 0} if client else {}),
        })
        # h2 took its limit of the frames that it receives from the settings that it had (16 KiB).
        self.h2.max_inbound_frame_size = FRAME_SIZE
        self.channel, self.client, self.name = channel, client, name
        self.streams: dict[int, _Stream] = {}
        self.draining = False             # GOAWAY sent or received: no new streams
        self.goaway_received = asyncio.Event()
        self.closed = asyncio.Event()
        self.since = time.monotonic()
        self.last_received = self.since
        self._send_lock = asyncio.Lock()
        self._freed = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._goaway_sent = False
        self._goaway_last: int | None = None      # the last stream of the GOAWAY received
        self._first = True
        self._unanswered = 0
        self._lost: BaseException | None = None
        self._reader: asyncio.Task | None = None
        self._tasks: set[asyncio.Task] = set()

    # -- The connection ------------------------------------------------------------------------------------------

    async def start(self) -> None:
        self.h2.initiate_connection()
        self.h2.increment_flow_control_window(CONNECTION_WINDOW - 65535)
        await self._flush()
        self._reader = asyncio.create_task(self._read(), name=f"link-read {self.name}")

    @property
    def lost(self) -> bool:
        return self._lost is not None

    @property
    def active(self) -> int:
        """The streams in course."""
        return len(self.streams)

    async def wait_closed(self) -> None:
        await self.closed.wait()

    async def close(self) -> None:
        """A cut: the channel closed, and every stream in course with it."""
        self._fail(LinkClosed("the connection was closed"))
        await self.channel.close()
        if self._reader is not None and self._reader is not asyncio.current_task():
            with contextlib.suppress(BaseException):
                await self._reader

    async def goaway(self) -> None:
        """No new streams on this connection (GOAWAY without error, sent outside h2: see the docstring of the module);
        those in course go on. The peer opens another one."""
        if self._goaway_sent or self.lost:
            return
        self._goaway_sent = self.draining = True
        frame = GoAwayFrame(stream_id=0, last_stream_id=self.h2.highest_inbound_stream_id,
                            error_code=ErrorCodes.NO_ERROR).serialize()
        async with self._send_lock:
            pending = self.h2.data_to_send()
            try:
                await self.channel.send(pending + frame)
            except Exception as e:
                self._fail(LinkClosed(f"the channel failed: {e}"))

    async def drain(self, timeout: float | None = None) -> None:
        """Wait until no stream is in course (at most `timeout` seconds), and close."""
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._idle.wait(), timeout)
        await self.close()

    async def keepalive(self, every: float = 20, misses: int = 2) -> None:
        """A PING every `every` seconds; after `misses` without an answer, the connection is dead and is closed."""
        while not self.lost:
            await asyncio.sleep(every)
            if self.lost:
                return
            if self._unanswered >= misses:
                log.warning("link %s: %d pings without an answer, the connection is dead", self.name, self._unanswered)
                await self.close()
                return
            self._unanswered += 1
            try:
                self.h2.ping(os.urandom(8))
                await self._flush()
            except Exception:
                return

    async def watch_idle(self, seconds: float) -> None:
        """Close the connection after `seconds` without receiving anything (the peer pings far more often)."""
        while not self.lost:
            left = self.last_received + seconds - time.monotonic()
            if left <= 0:
                log.warning("link %s: nothing received in %s s, the connection is dead", self.name, seconds)
                await self.close()
                return
            await asyncio.sleep(min(left, 1.0))

    def spawn(self, coroutine) -> asyncio.Task:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # -- Sending -------------------------------------------------------------------------------------------------

    async def _flush(self) -> None:
        async with self._send_lock:
            data = self.h2.data_to_send()
            if not data:
                return
            try:
                await self.channel.send(data)
            except Exception as e:
                self._fail(LinkClosed(f"the channel failed: {e}"))
                raise LinkClosed("the connection was lost") from e

    async def _send_body(self, stream: _Stream, body: bytes | AsyncIterable[bytes] | None) -> None:
        """The body, in pieces as the windows of the peer let them go, and the end of the stream."""
        if body is not None:
            if isinstance(body, (bytes, bytearray, memoryview)):
                await self._send_data(stream, bytes(body))
            else:
                async for chunk in body:
                    if chunk:
                        stream.body_started = True
                        await self._send_data(stream, chunk)
        self._check(stream)
        with contextlib.suppress(h2.exceptions.StreamClosedError):
            self.h2.end_stream(stream.id)
        await self._flush()

    async def _send_data(self, stream: _Stream, data: bytes) -> None:
        view = memoryview(data)
        while view:
            self._check(stream)
            try:
                window = self.h2.local_flow_control_window(stream.id)
            except h2.exceptions.StreamClosedError as e:
                raise LinkClosed("the stream is closed") from e
            if window <= 0:
                stream.window.clear()
                # Again after clearing: a WINDOW_UPDATE may have come in between.
                try:
                    if self.h2.local_flow_control_window(stream.id) <= 0:
                        await stream.window.wait()
                except h2.exceptions.StreamClosedError as e:
                    raise LinkClosed("the stream is closed") from e
                continue
            size = min(window, len(view), self.h2.max_outbound_frame_size)
            self.h2.send_data(stream.id, view[:size].tobytes())
            view = view[size:]
            await self._flush()

    def _check(self, stream: _Stream) -> None:
        if stream.closed or self.lost:
            raise stream.error or self._lost or LinkClosed("the stream is closed")

    def _wake_all(self) -> None:
        for stream in self.streams.values():
            stream.window.set()

    # -- Receiving -----------------------------------------------------------------------------------------------

    async def body(self, stream: _Stream) -> AsyncIterator[bytes]:
        """The body that arrives on a stream, piece by piece: each one acknowledged to the peer when it is taken, so
        that the peer sends more only as this end reads."""
        while True:
            item = await stream.chunks.get()
            if item is _END:
                return
            if isinstance(item, BaseException):
                raise item
            data, length = item
            if length and not self.lost:
                with contextlib.suppress(h2.exceptions.ProtocolError):
                    self.h2.acknowledge_received_data(length, stream.id)
                with contextlib.suppress(LinkClosed):
                    await self._flush()
            if data:                 # the end of a stream may come in an empty DATA frame
                yield data

    async def _read(self) -> None:
        reason: BaseException = LinkClosed("the tunnel was dropped")
        try:
            while True:
                data = await self.channel.receive()
                if data is None:
                    break
                self.last_received = time.monotonic()
                data = self._take_goaways(data)
                if data is None:
                    reason = LinkClosed("the peer closed the connection with an error")
                    break
                if data:
                    for event in self.h2.receive_data(data):
                        self._event(event)
                    await self._flush()
        except asyncio.CancelledError:
            raise
        except (h2.exceptions.ProtocolError, ValueError) as e:
            log.warning("link %s: protocol error, closing: %s", self.name, e)
            reason = LinkClosed(f"protocol error: {e}")
        except LinkClosed as e:
            reason = e
        except Exception as e:     # the channel failed
            reason = LinkClosed(f"the channel failed: {e}")
        finally:
            self._fail(reason)
            with contextlib.suppress(Exception):
                await self.channel.close()

    def _take_goaways(self, data: bytes) -> bytes | None:
        """The message without its GOAWAY frames, which this module takes itself (see the docstring of the module);
        None for a GOAWAY with an error, a cut. ValueError for a message that does not carry whole frames."""
        position = 0
        if self._first:
            self._first = False
            if not self.client and data.startswith(PREFACE):
                position = len(PREFACE)
        kept, start = [], 0
        while position < len(data):
            if position + 9 > len(data):
                raise ValueError("a message of the tunnel with half a frame")
            length = int.from_bytes(data[position:position + 3], "big")
            end = position + 9 + length
            if end > len(data):
                raise ValueError("a message of the tunnel with half a frame")
            if data[position + 3] == GOAWAY:
                if length < 8:
                    raise ValueError("a GOAWAY without its fields")
                last = int.from_bytes(data[position + 9:position + 13], "big") & 0x7FFFFFFF
                code = int.from_bytes(data[position + 13:position + 17], "big")
                if code != ErrorCodes.NO_ERROR:
                    log.warning("link %s: GOAWAY with error %s", self.name, code)
                    return None
                kept.append(data[start:position])
                start = end
                self._on_goaway(last)
            position = end
        if not kept:
            return data
        kept.append(data[start:])
        return b"".join(kept)

    def _on_goaway(self, last: int) -> None:
        self.draining = True
        self._goaway_last = last if self._goaway_last is None else min(last, self._goaway_last)
        self.goaway_received.set()
        if self.client:
            # The streams that the peer did not take: it will never answer them (RFC 9113, 6.8).
            for stream in [s for s in self.streams.values() if s.id > self._goaway_last]:
                self._reset(stream, ErrorCodes.CANCEL)
                self._finish(stream, LinkClosed("the peer did not take the request", retryable=True))

    def _event(self, event) -> None:
        if isinstance(event, h2.events.DataReceived):
            stream = self.streams.get(event.stream_id)
            if stream is not None and not stream.closed:
                stream.chunks.put_nowait((event.data, event.flow_controlled_length))
            elif event.flow_controlled_length:
                # Of a stream already forgotten: its window back to the connection.
                with contextlib.suppress(h2.exceptions.ProtocolError):
                    self.h2.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
            if event.stream_ended is not None:
                self._ended(event.stream_id)
        elif isinstance(event, h2.events.StreamEnded):
            self._ended(event.stream_id)
        elif isinstance(event, h2.events.StreamReset):
            stream = self.streams.get(event.stream_id)
            if stream is not None and stream.remote_ended and event.error_code == ErrorCodes.NO_ERROR:
                # The whole answer came, and the peer wants no more of the request (RFC 9113, 8.1): its body stops,
                # what came is still read.
                if stream.task is not None and not stream.task.done():
                    stream.task.cancel()
            elif stream is not None:
                stream.remote_ended = True
                refused = event.error_code == ErrorCodes.REFUSED_STREAM
                self._finish(stream, LinkClosed(f"the stream was reset ({event.error_code!r})", retryable=refused))
        elif isinstance(event, h2.events.WindowUpdated):
            if event.stream_id == 0:
                self._wake_all()
            elif (stream := self.streams.get(event.stream_id)) is not None:
                stream.window.set()
        elif isinstance(event, h2.events.RemoteSettingsChanged):
            self._wake_all()
        elif isinstance(event, h2.events.PingAckReceived):
            self._unanswered = 0
        elif isinstance(event, h2.events.ConnectionTerminated):     # never: the GOAWAY frames do not reach h2
            self._fail(LinkClosed("the peer ended the connection"))
        else:
            self._other(event)

    def _ended(self, stream_id: int) -> None:
        stream = self.streams.get(stream_id)
        if stream is not None and not stream.remote_ended:
            stream.remote_ended = True
            stream.chunks.put_nowait(_END)
            if stream.headers is not None and not stream.headers.done():
                stream.headers.set_exception(LinkClosed("the stream ended without headers"))

    def _other(self, event) -> None:
        """The events of one end (the client, the server)."""

    # -- The end of a stream and of the connection ---------------------------------------------------------------

    def _open(self, stream_id: int) -> _Stream:
        stream = _Stream(stream_id)
        self.streams[stream_id] = stream
        self._idle.clear()
        return stream

    def _reset(self, stream: _Stream, code: ErrorCodes) -> None:
        if self.lost:
            return
        with contextlib.suppress(h2.exceptions.ProtocolError, h2.exceptions.StreamClosedError, KeyError):
            self.h2.reset_stream(stream.id, code)

    def _finish(self, stream: _Stream, error: BaseException | None = None) -> None:
        """Forget a stream: with an error for whoever still waits for it, and what it received and nobody read given
        back to the window of the connection."""
        if stream.closed:
            return
        stream.closed = True
        stream.error = error or LinkClosed("the stream is closed")
        unread = 0
        while not stream.chunks.empty():                  # what nobody will read
            item = stream.chunks.get_nowait()
            if isinstance(item, tuple):
                unread += item[1]
        if error is not None:
            if stream.headers is not None and not stream.headers.done():
                stream.headers.set_exception(error)
                stream.headers.exception()                # retrieved: nobody may wait for it any more
            stream.chunks.put_nowait(error)
        stream.window.set()
        if unread and not self.lost:
            with contextlib.suppress(h2.exceptions.ProtocolError):
                self.h2.acknowledge_received_data(unread, stream.id)
        if stream.task is not None and not stream.task.done() and stream.task is not asyncio.current_task():
            stream.task.cancel()
        self.streams.pop(stream.id, None)
        self._freed.set()
        if not self.streams:
            self._idle.set()
        if not self.lost:
            self.spawn(self._quiet_flush())

    async def _quiet_flush(self) -> None:
        with contextlib.suppress(LinkClosed):
            await self._flush()

    def _fail(self, error: BaseException) -> None:
        if self._lost is not None:
            return
        self._lost = error
        self.draining = True
        for stream in list(self.streams.values()):
            self._finish(stream, error)
        for task in list(self._tasks):
            if task is not asyncio.current_task():
                task.cancel()
        self._freed.set()
        self._idle.set()
        self.closed.set()


# -- The client: the link ----------------------------------------------------------------------------------------

class Response:
    """The answer of the service to a request: its status, its headers and its body, read in pieces (async for). Closed
    before its end (aclose), the stream is reset: the service stops making it."""

    def __init__(self, connection: LinkClient, stream: _Stream, headers: list[tuple[bytes, bytes]]):
        self._connection, self._stream = connection, stream
        self.status = 0
        self.headers: list[tuple[str, str]] = []
        for name, value in headers:
            if name == b":status":
                self.status = int(value)
            elif not name.startswith(b":"):
                self.headers.append((name.decode("latin-1"), value.decode("latin-1")))

    def header(self, name: str) -> str | None:
        return next((v for n, v in self.headers if n == name.lower()), None)

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for chunk in self._connection.body(self._stream):
            yield chunk
        self._connection._finish(self._stream)

    async def read(self) -> bytes:
        return b"".join([chunk async for chunk in self])

    async def aclose(self) -> None:
        if not self._stream.closed:
            self._connection._reset(self._stream, ErrorCodes.CANCEL)
            self._connection._finish(self._stream, LinkClosed("the answer was abandoned"))


class LinkClient(Connection):
    """The end of the link: each request() opens a stream to the service. `window`, what each answer may have received and not
    yet read: with CONNECTION_WINDOW / window streams at most, those that nobody reads never stop the others."""

    def __init__(self, channel: Channel, *, name: str = "", window: int = STREAM_WINDOW):
        super().__init__(channel, client=True, name=name, window=window)

    async def request(self, method: str, path: str, headers=(), body: bytes | AsyncIterable[bytes] | None = None, *,
                      authority: str = "service", scheme: str = "http", timeout: float | None = None) -> Response:
        """Send a request and wait for the headers of its answer (at most `timeout` seconds). Its body (bytes, or an
        async iterable of pieces) goes out at the same time, as the windows let it. LinkClosed if the connection is
        going away or gone (retryable: the service did not take it)."""
        while True:
            if self.draining or self.lost:
                raise LinkClosed("the connection takes no new requests", retryable=True)
            if self.h2.open_outbound_streams < self.h2.remote_settings.max_concurrent_streams:
                break
            self._freed.clear()
            await self._freed.wait()
        stream_id = self.h2.get_next_available_stream_id()
        stream = self._open(stream_id)
        stream.headers = asyncio.get_running_loop().create_future()
        pseudo = [(b":method", method.encode()), (b":scheme", scheme.encode()),
                  (b":authority", authority.encode("latin-1")), (b":path", path.encode("latin-1"))]
        empty = body is None or (isinstance(body, (bytes, bytearray, memoryview)) and not body)
        self.h2.send_headers(stream_id, pseudo + clean_headers(headers), end_stream=empty)
        try:
            await self._flush()
            if not empty:
                stream.task = self.spawn(self._send_request_body(stream, body))
            headers = await asyncio.wait_for(asyncio.shield(stream.headers), timeout)
        except asyncio.TimeoutError:
            self._reset(stream, ErrorCodes.CANCEL)
            self._finish(stream, LinkClosed("the service did not answer in time"))
            raise
        except BaseException as e:
            if not stream.closed:
                self._reset(stream, ErrorCodes.CANCEL)
                self._finish(stream, e if isinstance(e, LinkClosed) else LinkClosed("the request was abandoned"))
            if isinstance(e, LinkClosed) and e.retryable and stream.body_started:
                raise LinkClosed(str(e)) from e       # part of the body is gone: not to another connection
            raise
        return Response(self, stream, headers)

    async def _send_request_body(self, stream: _Stream, body) -> None:
        try:
            await self._send_body(stream, body)
        except LinkClosed:
            pass                              # the stream ended first (an answer that did not wait for the body)
        except asyncio.CancelledError:
            raise
        except Exception as e:                # the body that came from the caller failed: the service stops
            log.info("link %s: the body of a request failed: %s", self.name, e)
            self._reset(stream, ErrorCodes.CANCEL)
            self._finish(stream, LinkClosed(f"the body of the request failed: {e}"))

    def _other(self, event) -> None:
        if isinstance(event, h2.events.ResponseReceived):
            stream = self.streams.get(event.stream_id)
            if stream is not None and stream.headers is not None and not stream.headers.done():
                stream.headers.set_result(event.headers)


# -- The server: the listener ------------------------------------------------------------------------------------

@dataclass
class Request:
    """A request that came down the tunnel: `body` gives its pieces as they arrive (empty if it has none)."""
    method: str
    path: str
    authority: str
    headers: list[tuple[str, str]]
    body: AsyncIterator[bytes]
    has_body: bool


@dataclass
class Reply:
    """The answer to a Request: `body`, bytes or an async iterable of pieces, goes back as it is made."""
    status: int
    headers: list[tuple[str, str]] = field(default_factory=list)
    body: bytes | AsyncIterable[bytes] = b""


Handler = Callable[[Request], Awaitable[Reply]]


class LinkServer(Connection):
    """The end of the listener: each stream that the link opens is a Request for `handler`, cancelled if the link resets
    it (the caller went away) or the connection is lost."""

    def __init__(self, channel: Channel, handler: Handler, *, name: str = ""):
        super().__init__(channel, client=False, name=name)
        self.handler = handler

    def _other(self, event) -> None:
        if isinstance(event, h2.events.RequestReceived):
            if self._goaway_sent and self._refuse(event):
                return
            stream = self._open(event.stream_id)
            # Taken now: a small body and the end of the stream may come in the same message as the headers, and have
            # been read before the handler starts.
            stream.has_body = event.stream_ended is None
            if event.stream_ended is not None:
                stream.remote_ended = True
                stream.chunks.put_nowait(_END)
            stream.task = self.spawn(self._serve(stream, event.headers))

    def _refuse(self, event) -> bool:
        """After its GOAWAY, this end takes no new stream: refused, so that the link sends it on another connection."""
        if self._goaway_last_sent is not None and event.stream_id <= self._goaway_last_sent:
            return False
        with contextlib.suppress(h2.exceptions.ProtocolError, h2.exceptions.StreamClosedError):
            self.h2.reset_stream(event.stream_id, ErrorCodes.REFUSED_STREAM)
        return True

    _goaway_last_sent: int | None = None

    async def goaway(self) -> None:
        self._goaway_last_sent = self.h2.highest_inbound_stream_id
        await super().goaway()

    async def _serve(self, stream: _Stream, headers: list[tuple[bytes, bytes]]) -> None:
        pseudo = {n: v for n, v in headers if n.startswith(b":")}
        request = Request(method=pseudo.get(b":method", b"GET").decode(), path=pseudo.get(b":path", b"/").decode("latin-1"),
                          authority=pseudo.get(b":authority", b"").decode("latin-1"),
                          headers=_text([(n, v) for n, v in headers if not n.startswith(b":")]),
                          body=self.body(stream), has_body=stream.has_body)
        sent = False
        reply = None
        try:
            reply = await self.handler(request)
            self._check(stream)
            empty = isinstance(reply.body, (bytes, bytearray)) and not reply.body
            self.h2.send_headers(stream.id, [(b":status", str(reply.status).encode())] + clean_headers(reply.headers),
                                 end_stream=empty)
            sent = True
            await self._flush()
            if not empty:
                await self._send_body(stream, reply.body)
            self._finish_served(stream)
        except asyncio.CancelledError:
            raise
        except LinkClosed:
            self._finish(stream, LinkClosed("the stream is closed"))
        except Exception as e:
            log.exception("link %s: the request %s %s failed", self.name, request.method, without_query(request.path))
            if not sent and not stream.closed and not self.lost:
                with contextlib.suppress(Exception):
                    self.h2.send_headers(stream.id, [(b":status", b"502"), (b"content-type", b"text/plain")])
                    await self._send_body(stream, f"the listener failed: {type(e).__name__}".encode())
                    self._finish_served(stream)
                    return
            self._reset(stream, ErrorCodes.INTERNAL_ERROR)
            self._finish(stream, LinkClosed("the answer failed"))
        finally:
            closer = getattr(getattr(reply, "body", None), "aclose", None)
            if closer is not None:
                with contextlib.suppress(Exception):
                    await closer()

    def _finish_served(self, stream: _Stream) -> None:
        """The answer is out: if the request still has body coming, the link is told to stop it (RST_STREAM without
        error: an answer that did not need the rest, RFC 9113, 8.1)."""
        if not stream.remote_ended:
            self._reset(stream, ErrorCodes.NO_ERROR)
        self._finish(stream)
