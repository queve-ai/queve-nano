"""The listener of the tunnel (docs/design/service-link.md; docs/service-development-guide.md, «El escuchador»): the
service opens a connection to queve (wss://<queve>/link/v1/connect) and receives through it everything that queve
sends it (its calls back, its events, the routes of the proxy, the pieces of an answer), without an address that queve
reaches. The service does not change: the listener passes each request, as it came, to its process (`target`, by
default http://127.0.0.1:8000) and the answer back, in pieces as it is made.

    python -m queve_service.link --queve https://ai.localhost --service <name> [--target http://127.0.0.1:8000]
                                 [--tunnels 1] [--back 127.0.0.1:8001] [--credential-file <file>]
                                 [--manifest queve-service.toml] [--ca-file <pem> | --insecure]

The credential: QUEVE_LINK_CREDENTIAL, or the file of --credential-file, read again at every connection (rotating it is
writing the file: the next connection takes the new one). That of enrolment (qreg-…), with which the service was registered;
or, in cpu and sim, the credential of development of the service (`docker exec <service-link> python auth.py credential <name>`).

- **--manifest:** the one with which this process runs. Once another one is registered, queve opens no more tunnels to it:
  the process that has the new one takes its place, and no request goes to one that does not expect it.

- **Several tunnels** (--tunnels): the link sends each request down the one with fewer in course.
- **Reconnection** (queve_common.link.dialer): a tunnel that drops is opened again at once, and then after 1 s, 2 s… up to 30 s, with a little
  chance; one that queve refuses (its credential), after 30 s.
- **GOAWAY from queve** (the rotation of a tunnel, the relay of the link, an expired credential): another tunnel opens
  before the old one goes, and the old one ends what it has.
- **Stopping** (SIGTERM, Ctrl+C): a GOAWAY to queve from every tunnel, what is in course ends (at most 30 s), and out.
- **The way back** (--back; docs/design/service-link.md, 4.6): a local address for what the service asks of queve (its
  internal API, the public API, the models, the API of another service). The service gives it as the address of queve
  (GOVERNANCE_URL=http://127.0.0.1:8001, QUEVE_OPENAI_URL=http://127.0.0.1:8001/api/openai/v1), and the listener passes
  each request, as it came, to https://<queve>/link/v1/<its path> with the credential of the tunnel; the link of queve
  lets through only the APIs of the services, with the credential of the process of the service. Only this machine
  should reach it (by default, the loopback): whoever reaches it speaks with the credential of the tunnel.

It needs aiohttp and h2 (requirements-link.txt of the SDK), which a service that does not use it does not install.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import ssl as ssllib
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

import aiohttp
import yarl
from queve_common import link as names
from queve_common.link.dialer import IDLE_SECONDS, MAX_DELAY, Dialer, Refused
from queve_common.link.protocol import HOP_HEADERS, Reply, Request, without_query

__all__ = ["Listener", "Refused", "main", "ssl_context"]

log = logging.getLogger("queve_service.link")


Credential = str | Callable[[], str]


class Listener(Dialer):
    """The tunnels of a service to a queve, kept open until stop()."""

    def __init__(self, queve: str, service: str, credential: Credential, target: str = "http://127.0.0.1:8000", *,
                 tunnels: int = 1, ssl: ssllib.SSLContext | bool | None = None, stop_seconds: float = 30,
                 idle_seconds: float = IDLE_SECONDS, max_delay: float = MAX_DELAY, back: str | None = None,
                 manifest: dict | None = None):
        if not names.valid_service(service):
            raise ValueError(f"not the name of a service: {service!r}")
        super().__init__(queve, service, self._who, self._handle, tunnels=tunnels, ssl=ssl, stop_seconds=stop_seconds,
                         idle_seconds=idle_seconds, max_delay=max_delay)
        # The way back: where it listens for the service ("host:port"; port 0, any free one) and where it sends.
        self.back = back
        self.back_url = ""                     # http://host:port, once started
        self.queve_back = queve.rstrip("/") + names.BACK_PREFIX
        self._back_runner = None
        self._up: aiohttp.ClientSession | None = None
        self.service, self.target = service, target.rstrip("/")
        self._credential = credential
        self._manifest = names.manifest_digest(manifest) if manifest is not None else ""
        self._local: aiohttp.ClientSession | None = None

    def credential(self) -> str:
        return self._credential() if callable(self._credential) else self._credential

    def runs(self, manifest: dict) -> None:
        """The process has another manifest from now on, which queve has already: its tunnels open again with it."""
        self._manifest = names.manifest_digest(manifest)
        self.move()

    def _who(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.credential()}", names.SERVICE_HEADER: self.service,
                **({names.MANIFEST_HEADER: self._manifest} if self._manifest else {})}

    # -- Its life ----------------------------------------------------------------------------------------------

    async def start(self) -> None:
        # To the process of the service: the bytes as they come (no decompression), no redirection followed, no time
        # limit but that of connecting (an answer in pieces may last long).
        self._local = aiohttp.ClientSession(auto_decompress=False,
                                            timeout=aiohttp.ClientTimeout(total=None, sock_connect=10))
        await super().start()
        if self.back is not None:
            await self._start_back()

    async def _close(self) -> None:
        await super()._close()
        if self._back_runner is not None:
            await self._back_runner.cleanup()
        for session in (self._local, self._up):
            if session is not None and not session.closed:
                await session.close()

    # -- Each request --------------------------------------------------------------------------------------------

    async def _handle(self, request: Request) -> Reply:
        """The request to the process of the service as it came, and its answer back in pieces."""
        headers: list[tuple[str, str]] = []
        cookies = []
        for name, value in request.headers:
            if name == "cookie":                  # HTTP/2 may split it; HTTP/1.1 wants one (RFC 9113, 8.2.3)
                cookies.append(value)
            elif name not in HOP_HEADERS:
                headers.append((name, value))
        if cookies:
            headers.append(("cookie", "; ".join(cookies)))
        if request.authority:
            headers.append(("host", request.authority))
        data = request.body if request.has_body else None
        # The path as it came, encoded: not normalised again (an %2F stays an %2F).
        url = yarl.URL(self.target + request.path, encoded=True)
        answer = await self._local.request(request.method, url, headers=headers, data=data,
                                           allow_redirects=False, skip_auto_headers=("User-Agent", "Accept-Encoding",
                                                                                     "Content-Type"))

        async def body():
            try:
                async for chunk in answer.content.iter_any():
                    yield chunk
            finally:
                answer.release()

        out = [(name.decode("latin-1").lower(), value.decode("latin-1")) for name, value in answer.raw_headers]
        return Reply(answer.status, [(n, v) for n, v in out if n not in HOP_HEADERS], body())


    # -- The way back --------------------------------------------------------------------------------------------

    async def _start_back(self) -> None:
        from aiohttp import web

        host, _, port = self.back.rpartition(":")
        self._up = aiohttp.ClientSession(auto_decompress=False,
                                         timeout=aiohttp.ClientTimeout(total=None, sock_connect=10))
        application = web.Application(client_max_size=0)
        application.router.add_route("*", "/{tail:.*}", self._back)
        self._back_runner = web.AppRunner(application, access_log=None, handler_cancellation=True,
                                          shutdown_timeout=self.stop_seconds)
        await self._back_runner.setup()
        site = web.TCPSite(self._back_runner, host.strip("[]") or "127.0.0.1", int(port or 0))
        await site.start()
        bound = self._back_runner.addresses[0]
        self.back_url = f"http://{bound[0] if ':' not in bound[0] else f'[{bound[0]}]'}:{bound[1]}"
        log.info("the way back of %s: %s (GOVERNANCE_URL=%s, QUEVE_OPENAI_URL=%s/api/openai/v1)", self.service,
                 self.back_url, self.back_url, self.back_url)

    async def _back(self, request):
        """A request of the service to queve: to https://<queve>/link/v1/<its path>, as it came, with the credential of
        the tunnel; the answer back in pieces. What queve does not let through, it says (403, 404…)."""
        from aiohttp import web

        headers = [(name, value) for name, value in request.headers.items()
                   if name.lower() not in BACK_DROPPED]
        headers += [(names.SERVICE_HEADER, self.service), (names.CREDENTIAL_HEADER, self.credential())]
        data = None
        if request.content_length:
            headers.append(("Content-Length", str(request.content_length)))
            data = request.content.iter_any()
        elif request.content_length is None and request.body_exists:
            data = request.content.iter_any()
        url = yarl.URL(self.queve_back + request.raw_path, encoded=True)
        try:
            answer = await self._up.request(request.method, url, headers=headers, data=data, allow_redirects=False,
                                            ssl=self.ssl if self.ssl is not None else True,
                                            skip_auto_headers=("User-Agent", "Accept-Encoding", "Content-Type"))
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
            log.info("the way back of %s: %s %s did not reach queve: %s", self.service, request.method,
                     without_query(request.raw_path), type(e).__name__)
            return web.json_response({"error": {"message": f"queve does not answer now: {type(e).__name__}",
                                                "code": "unavailable"}}, status=503)
        try:
            response = web.StreamResponse(status=answer.status, reason=answer.reason)
            for name, value in answer.headers.items():
                if name.lower() not in HOP_HEADERS and name.lower() != "content-length":
                    response.headers.add(name, value)
            if answer.content_length is not None:
                response.content_length = answer.content_length
            await response.prepare(request)
            async for chunk in answer.content.iter_any():
                await response.write(chunk)
            await response.write_eof()
            return response
        except (aiohttp.ClientError, asyncio.TimeoutError):
            # Cut in the middle: the service sees an answer that did not end, never a short one taken as whole.
            if request.transport is not None:
                request.transport.close()
            return response
        finally:
            answer.release()


# What the way back does not pass on: the headers of one connection, the length (set again), what says where the
# request comes from, and those of the link, which the listener puts itself.
BACK_DROPPED = (HOP_HEADERS | {"content-length", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto",
                               "forwarded", "x-real-ip", "via"}
                | {h.lower() for h in (names.SERVICE_HEADER, names.TUNNEL_HEADER, names.CREDENTIAL_HEADER)})


def ssl_context(ca_file: str | None = None, insecure: bool = False) -> ssllib.SSLContext | bool | None:
    """The TLS of the connection to queve: a CA of its own (the internal one of Caddy, in cpu and sim), or none checked
    (--insecure: only for a queve of development on this machine)."""
    if insecure:
        return False
    if ca_file:
        return ssllib.create_default_context(cafile=ca_file)
    return None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m queve_service.link", description=__doc__.split("\n\n")[0])
    parser.add_argument("--queve", default=os.environ.get("QUEVE_URL", ""), help="the public address of queve")
    parser.add_argument("--service", required=True, help="the name of the service, as its manifest says")
    parser.add_argument("--target", default="http://127.0.0.1:8000", help="where the process of the service listens")
    parser.add_argument("--tunnels", type=int, default=1, help="tunnels at once (default 1)")
    parser.add_argument("--back", metavar="HOST:PORT",
                        help="the way back: where the service asks queve (its GOVERNANCE_URL), e.g. 127.0.0.1:8001")
    parser.add_argument("--credential-file", help="the file of the credential (default: QUEVE_LINK_CREDENTIAL)")
    parser.add_argument("--manifest", help="the queve-service.toml with which this process runs")
    parser.add_argument("--ca-file", help="the CA of the certificate of queve")
    parser.add_argument("--insecure", action="store_true", help="do not check the certificate (development)")
    args = parser.parse_args(argv)
    if not args.queve:
        parser.error("the address of queve: --queve or QUEVE_URL")
    logging.basicConfig(level=os.environ.get("QUEVE_LINK_LOG_LEVEL", "INFO"), format="%(asctime)s %(message)s")

    if args.credential_file:
        path = Path(args.credential_file)

        def credential() -> str:
            return path.read_text().strip()
    else:
        def credential() -> str:
            return os.environ.get("QUEVE_LINK_CREDENTIAL", "")

    manifest = tomllib.loads(Path(args.manifest).read_text(encoding="utf-8")) if args.manifest else None

    async def run():
        listener = Listener(args.queve, args.service, credential, args.target, tunnels=args.tunnels,
                            ssl=ssl_context(args.ca_file, args.insecure), back=args.back, manifest=manifest)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda: asyncio.ensure_future(listener.stop()))
        await listener.run()

    asyncio.run(run())
    sys.exit(0)


if __name__ == "__main__":
    main()
