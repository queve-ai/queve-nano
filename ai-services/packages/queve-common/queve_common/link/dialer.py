"""The end of a tunnel that opens it (docs/design/service-link.md, 3.3 and 6): keeps the tunnels to the link of queve, each
one a WebSocket to CONNECT_PATH, and gives each request that comes down one of them to a handler. Whoever is behind the
tunnel uses it with its own headers and its own handler: the listener of a service (queve_service.link, in the SDK) and a
runner (worker/agent/runner/tunnel.py). It needs aiohttp and h2.

- **Reconnection:** a tunnel that drops is opened again at once, and then after 1 s, 2 s… up to `max_delay`, with a little
  chance; one that queve refuses (its credential), after `max_delay`; one that a link that is stopping turns away (503), a
  moment later, for its relief answers at the same address.
- **GOAWAY from queve** (the rotation of a tunnel, an expired credential): another tunnel opens before the old one goes, and
  the old one ends what it has.
- **move():** the same, asked by the link before it stops: another tunnel opens while this one still takes requests.
- **stop():** a GOAWAY from every tunnel, what is in course ends (at most `stop_seconds`), and out."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import random
import ssl as ssllib
import uuid
from collections.abc import Callable

import aiohttp

from . import CONNECT_PATH, SUBPROTOCOL, TUNNEL_HEADER
from .protocol import MAX_MESSAGE, Handler, LinkServer, WebSocketChannel

log = logging.getLogger("queve.link.dialer")
# The link pings every 20 s: nothing received in this long, and the tunnel is dead.
IDLE_SECONDS = 60
FIRST_DELAY, MAX_DELAY = 1.0, 30.0
STOPPING_DELAY, STOPPING_TRIES = 0.2, 50


class Refused(Exception):
    """Queve does not open the tunnel: its credential is not valid (401, 403), or there are too many tunnels (429)."""


class Stopping(Exception):
    """The link that answered is stopping (503): another one takes its place at the same address."""


class Dialer:
    """The tunnels of `name` to a queve, kept open until stop(). `headers()` gives those that say who it is, asked again at
    every connection, so that a new credential is used from the next one on."""

    def __init__(self, queve: str, name: str, headers: Callable[[], dict[str, str]], handler: Handler, *,
                 tunnels: int = 1, ssl: ssllib.SSLContext | bool | None = None, stop_seconds: float = 30,
                 idle_seconds: float = IDLE_SECONDS, max_delay: float = MAX_DELAY):
        self.url = queve.rstrip("/").replace("https://", "wss://", 1).replace("http://", "ws://", 1) + CONNECT_PATH
        self.name, self.count, self._headers, self._handler = name, tunnels, headers, handler
        self.ssl, self.stop_seconds, self.idle_seconds, self.max_delay = ssl, stop_seconds, idle_seconds, max_delay
        self.connections: set[LinkServer] = set()
        self.connects = 0                      # tunnels opened, ever (the tests count the reconnections)
        self._moved: dict[LinkServer, asyncio.Event] = {}
        self._stopping = asyncio.Event()
        self._stopped = asyncio.Event()
        self._session: aiohttp.ClientSession | None = None
        self._keepers: list[asyncio.Task] = []
        self._draining: set[asyncio.Task] = set()

    @property
    def connected(self) -> int:
        """The tunnels that take new requests now."""
        return sum(1 for c in self.connections if not c.draining and not c.lost)

    async def start(self) -> None:
        self._session = aiohttp.ClientSession()
        self._keepers = [asyncio.create_task(self._keep(n), name=f"link-keep {self.name} {n}")
                         for n in range(self.count)]

    async def run(self) -> None:
        """Start, and keep the tunnels until stop()."""
        await self.start()
        await self._stopped.wait()

    async def stop(self) -> None:
        """A GOAWAY from every tunnel; what is in course ends (at most stop_seconds); then everything closes."""
        if self._stopping.is_set():
            return
        self._stopping.set()
        for task in self._keepers:
            task.cancel()
        connections = list(self.connections)
        for connection in connections:
            await connection.goaway()
        await asyncio.gather(*(c.drain(self.stop_seconds) for c in connections), return_exceptions=True)
        await self._close()
        self._stopped.set()

    async def _close(self) -> None:
        for task in [*self._keepers, *self._draining]:
            task.cancel()
        await asyncio.gather(*self._keepers, *self._draining, return_exceptions=True)
        for connection in list(self.connections):
            await connection.close()
        if self._session is not None and not self._session.closed:
            await self._session.close()

    async def wait_connected(self, count: int | None = None, timeout: float = 30) -> None:
        """Until `count` tunnels (all of them, by default) take requests."""
        async def connected():
            while self.connected < (count or self.count):
                await asyncio.sleep(0.02)
        await asyncio.wait_for(connected(), timeout)

    def move(self) -> None:
        """Every tunnel, opened again, and the ones of now go on until queve closes them."""
        for moved in self._moved.values():
            moved.set()

    # -- Each tunnel ---------------------------------------------------------------------------------------------

    async def _keep(self, slot: int) -> None:
        """One of the tunnels: open it, and again when it drops (with a growing wait), when queve says GOAWAY (at once: the
        old one ends what it has meanwhile) or when it is asked to move."""
        delay, turned_away = FIRST_DELAY, 0
        while not self._stopping.is_set():
            try:
                connection = await self._open(slot)
            except Refused as e:
                log.warning("queve refuses the tunnel of %s: %s", self.name, e)
                await self._wait(self.max_delay)
                continue
            except Stopping:
                turned_away += 1
                await self._wait(STOPPING_DELAY if turned_away <= STOPPING_TRIES else min(self.max_delay, 5))
                continue
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
                log.info("the tunnel of %s does not connect (%s): again in %.0f s", self.name, e, delay)
                await self._wait(delay)
                delay = min(delay * 2, self.max_delay)
                continue
            delay, turned_away = FIRST_DELAY, 0
            moved = self._moved[connection]
            waits = [asyncio.create_task(w) for w in (connection.wait_closed(), connection.goaway_received.wait(),
                                                      moved.wait())]
            try:
                await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for wait in waits:
                    wait.cancel()
            if (connection.goaway_received.is_set() or moved.is_set()) and not connection.lost:
                log.info("queve asks for another tunnel of %s: opening it", self.name)
                self._drain(connection)
                continue
            if not self._stopping.is_set():
                log.info("the tunnel of %s dropped: connecting again", self.name)
                # Once at once (a relay of the link, a reload); a tunnel that drops again waits more.
                await self._wait(random.uniform(0, 0.2))

    def _drain(self, connection: LinkServer) -> None:
        async def drain():
            await connection.wait_closed()     # the link closes it when its streams end
        self._background(drain())

    def _background(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._draining.add(task)
        task.add_done_callback(self._draining.discard)

    async def _wait(self, seconds: float) -> None:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._stopping.wait(), seconds * random.uniform(1.0, 1.2))

    async def _open(self, slot: int) -> LinkServer:
        tunnel = f"{self.name}-{slot}-{uuid.uuid4().hex[:6]}"
        try:
            ws = await self._session.ws_connect(self.url, headers={**self._headers(), TUNNEL_HEADER: tunnel},
                                                protocols=(SUBPROTOCOL,), ssl=self.ssl if self.ssl is not None else True,
                                                max_msg_size=MAX_MESSAGE, autoping=True, compress=0,
                                                timeout=aiohttp.ClientWSTimeout(ws_receive=None, ws_close=10))
        except aiohttp.WSServerHandshakeError as e:
            if e.status == 409:
                raise Refused("409: queve has another manifest of this service: the two need the same version of it") from e
            if e.status in (401, 403, 429):
                raise Refused(f"{e.status} {e.message}") from e
            if e.status == 503 and e.headers is not None and e.headers.get("Retry-After") == "0":
                raise Stopping from e
            raise
        connection = LinkServer(WebSocketChannel(ws), self._handler, name=tunnel)
        self._moved[connection] = asyncio.Event()
        await connection.start()
        self.connections.add(connection)
        self.connects += 1
        connection.spawn(connection.watch_idle(self.idle_seconds))
        self._background(self._forget_when_closed(connection))
        log.info("tunnel %s of %s connected to %s", tunnel, self.name, self.url)
        return connection

    async def _forget_when_closed(self, connection: LinkServer) -> None:
        await connection.wait_closed()
        self.connections.discard(connection)
        self._moved.pop(connection, None)
