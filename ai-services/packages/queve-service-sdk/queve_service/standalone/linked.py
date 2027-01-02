"""A service of this machine in a queve that is running, with one command (docs/service-development-guide.md, 13.11;
scripts/service-dev.sh run <folder> --link <queve>): it is registered there with a credential of enrolment, its process runs
here with its own database, and its tunnel takes to it what queve sends it. At the end (Ctrl+C) it is taken out.

    python -m queve_service.standalone.linked <folder> --queve https://<queve> [--port N] [--project <ref>]…
        [--credential-file <file>] [--wait SECONDS] [--keep] [--noreload] [--ready <file>] [--calls <file>]

**The credential** (qreg-…, which the administration of that queve gives): QUEVE_ENROLMENT, --credential-file, or
~/.config/queve/enrolment-<name>, that only its owner reads (600). It never reaches the process of the service.

- **The manifest** is registered again when it changes, and the process starts again with it. What queve refuses of it is said,
  and the one before stays.
- **The code** is read again when it changes (the runserver of Django; not with --noreload).
- **Its name already registered by another** (two sessions with the same service): it ends saying so, or it waits (--wait).
- **--ready** writes there, once queve has it connected, where it is; **--calls**, a line for each request that the process
  answers, without its content (calls.py): both for the tests (testing.py, registered_queve).

It needs what the listener needs (requirements-link.txt)."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import signal
import socket
import ssl
import subprocess
import sys
import tomllib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlsplit

import httpx

from queve_service.link import Listener

SETTINGS = "queve_service.standalone.settings"
API = "/api/queve/v1"
MANIFEST = "queve-service.toml"
START_SECONDS, CONNECT_SECONDS = 90, 60
# Between two looks: at its manifest and its process, at a name that is taken, and at why a tunnel is not open.
LOOK, TAKEN, WHY = 1, 3, 10


class Problem(Exception):
    """Why it does not go on, for whoever develops."""


class Refused(Problem):
    """What queve answers to the registration."""

    def __init__(self, status: int, code: str, message: str):
        self.status, self.code = status, code
        super().__init__(f"{message} ({status} {code})".strip())


def say(text: str) -> None:
    print(text, flush=True)


def credential_of(name: str, file: str = "") -> Callable[[], str]:
    """Where the credential is read, again at each use (rotating it is writing the file)."""
    if given := "" if file else os.environ.get("QUEVE_ENROLMENT", ""):
        return lambda: given
    path = Path(file).expanduser() if file else Path.home() / ".config" / "queve" / f"enrolment-{name}"
    if not path.is_file():
        raise Problem(f"no credential of enrolment for {name}: the administration of that queve gives it (/admin/services/); "
                      f"keep it with: install -m 600 /dev/stdin {path}")
    if path.stat().st_mode & 0o077:
        raise Problem(f"{path} has a credential: only you should read it (chmod 600)")

    def read() -> str:
        return path.read_text(encoding="utf-8").strip()
    if not read().startswith("qreg-"):
        raise Problem(f"{path} is not a credential of enrolment (qreg-…)")
    return read


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


Piece = TypeVar("Piece")


class Linked:
    def __init__(self, folder: Path, queve: str, credential: Callable[[], str], *, port: int = 0, projects=(), wait: float = 0,
                 keep: bool = False, reload: bool = True, ready: str = "", calls: str = ""):
        self.folder, self.name, self.queve, self.credential = folder, folder.name, queve.rstrip("/"), credential
        self.port, self.back = port or free_port(), free_port()
        self.projects, self.wait, self.keep, self.reload = list(projects), wait, keep, reload
        self.ready, self.calls = ready, calls
        self.tls = ssl.create_default_context()             # with SSL_CERT_FILE, if there is one
        self.registered = False
        self.found: dict = {}
        self.process: subprocess.Popen | None = None
        self.listener: Listener | None = None
        self.stopping = asyncio.Event()

    # -- Its registration ----------------------------------------------------------------------------------------------------

    def manifest(self) -> str:
        return (self.folder / MANIFEST).read_text(encoding="utf-8")

    async def ask(self, method: str, body: dict | None = None) -> dict:
        async with httpx.AsyncClient(verify=self.tls, timeout=60) as client:
            try:
                answer = await client.request(method, f"{self.queve}{API}/admin/services/{self.name}", json=body,
                                              headers={"Authorization": f"Bearer {self.credential()}"})
            except httpx.HTTPError as e:
                hint = " Has it a certificate of its own? QUEVE_CA=<its root certificate>" if "CERTIFICATE_VERIFY" in str(e) else ""
                raise Problem(f"{self.queve} does not answer: {e or type(e).__name__}.{hint}") from None
        try:
            found = answer.json()
        except ValueError:
            found = {}
        if answer.status_code >= 400 or not isinstance(found, dict):
            error = found.get("error") if isinstance(found, dict) else None
            error = error if isinstance(error, dict) else {}
            raise Refused(answer.status_code, str(error.get("code", "")), str(error.get("message") or answer.text[:200]))
        return found

    async def register(self, text: str) -> None:
        body = {"manifest": text, "version": f"{datetime.now():%Y-%m-%d %H:%M}",
                **({"projects": self.projects} if self.projects else {})}
        end, said = asyncio.get_running_loop().time() + self.wait, False
        while True:
            try:
                self.found = await self.ask("PUT", body)
                self.registered = True
                return
            except Refused as e:
                if e.code != "name_taken" or asyncio.get_running_loop().time() >= end:
                    raise
                if not said:
                    say(f"    {e}\n    waiting for its turn, {self.wait:.0f} s at most")
                    said = True
            if await self.stopped_in(TAKEN):
                raise asyncio.CancelledError

    async def stopped_in(self, seconds: float) -> bool:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self.stopping.wait(), seconds)
        return self.stopping.is_set()

    def started(self, piece: Piece | None) -> Piece:
        """Its process or its listener, for what is done only while they run."""
        if piece is None:
            raise Problem(f"{self.name} is not running")
        return piece

    # -- Its process ---------------------------------------------------------------------------------------------------------

    def environment(self) -> dict[str, str]:
        given = self.found.get("environment") or {}
        back = f"http://127.0.0.1:{self.back}"
        out = {"QUEVE_ENROLMENT", "QUEVE_URL", "QUEVE_API_KEY", "QUEVE_PROJECT_TOKEN"}
        return {**{k: v for k, v in os.environ.items() if k not in out}, **given, "DJANGO_SETTINGS_MODULE": SETTINGS,
                "QUEVE_SERVICE": self.name, "STANDALONE_LINKED": "1", "STANDALONE_DEBUG": "0", "GOVERNANCE_URL": back,
                "QUEVE_OPENAI_URL": f"{back}/api/openai/v1", "STANDALONE_HOSTS": urlsplit(self.queve).hostname or "",
                # Its own, the same while it is the same registration.
                "PORTAL_SECRET_KEY": hashlib.sha256(f"secret:{given.get('QUEVE_PROCESS_TOKEN')}".encode()).hexdigest(),
                "STANDALONE_CALLS": self.calls, "PYTHONUNBUFFERED": "1",
                "DJANGO_RUNSERVER_HIDE_WARNING": "true"}

    def start_process(self) -> None:
        env = self.environment()
        done = subprocess.run([sys.executable, "-m", "django", "migrate", "--verbosity", "0"], env=env, cwd=self.folder.parent)
        if done.returncode:
            raise Problem(f"{self.name} does not start: its migrations, above")
        # A group of its own: Ctrl+C is for this process, which first ends what is in course.
        self.process = subprocess.Popen(
            [sys.executable, "-m", "django", "runserver", f"127.0.0.1:{self.port}", *([] if self.reload else ["--noreload"])],
            env=env, cwd=self.folder.parent, start_new_session=True)

    async def healthy(self) -> None:
        async with httpx.AsyncClient(timeout=5) as client:
            for _ in range(START_SECONDS * 5):
                if self.started(self.process).poll() is not None:
                    raise Problem(f"{self.name} does not start: why, above")
                with contextlib.suppress(httpx.HTTPError):
                    # Any address: the addresses of the service are read with the first one, and what is wrong with them.
                    if (await client.get(f"http://127.0.0.1:{self.port}/health")).status_code == 200:
                        return
                if await self.stopped_in(0.2):
                    return
        raise Problem(f"{self.name} did not answer in {START_SECONDS} s")

    def stop_process(self) -> None:
        if self.process is None:
            return
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.process.pid, signal.SIGTERM)
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait()
        self.process = None

    # -- Its life --------------------------------------------------------------------------------------------------------------

    async def connected(self) -> None:
        """Until queve says that it has it (the link tells it when the tunnel opens)."""
        end = asyncio.get_running_loop().time() + CONNECT_SECONDS
        while not self.stopping.is_set():
            if self.started(self.listener).connected and (await self.ask("GET")).get("state") == "active":
                return
            if asyncio.get_running_loop().time() > end:
                raise Problem("its tunnel does not open: does that queve have its link on (SERVICE_LINK_ENABLED)?")
            await self.stopped_in(0.3)

    def paths(self, manifest: dict) -> list[str]:
        """Those of its API."""
        found = [p for r in manifest.get("route", ()) for p in r.get("paths", ())]
        described = self.folder / "openapi.yaml"
        if not found and described.is_file():
            found = [API + p for p in re.findall(r"^  (/\S*):\s*$", described.read_text(encoding="utf-8"), re.M)]
        return [p for p in found if p.startswith(API)]

    def where(self, manifest: dict) -> list[str]:
        projects = self.found.get("projects") or []
        pages = [p["path"] for p in manifest.get("page", ()) if "{" not in p.get("path", "{") and p.get("scope", "project") == "project"]
        lines = [f"==> {self.name} is in {self.queve}, only for the members of its projects of development:"]
        for project in projects:
            lines.append(f"    «{project['name']}» ({project['id']}): {self.queve}/p/{project['id']}/")
            lines += [f"        its page: {self.queve}/p/{project['id']}/{path}" for path in pages]
        lines += [f"    its API: {self.queve}{path}" for path in self.paths(manifest)]
        end = "it stays registered, asleep, until its credential expires" if self.keep else "it is taken out of that queve"
        return [*lines, f"    its process: http://127.0.0.1:{self.port}; what it does, below. Ctrl+C: {end}"]

    def tell_ready(self, manifest: dict) -> None:
        """To who started it, in the file of --ready: whole or not there."""
        done = Path(self.ready + ".new")
        done.write_text(json.dumps({"projects": self.found.get("projects"), "port": self.port, "paths": self.paths(manifest)}))
        done.replace(self.ready)

    async def run(self) -> None:
        text = self.manifest()
        manifest = tomllib.loads(text)
        await self.register(text)
        try:
            await asyncio.to_thread(self.start_process)
            await self.healthy()
            self.listener = Listener(self.queve, self.name, self.credential, f"http://127.0.0.1:{self.port}", ssl=self.tls,
                                     back=f"127.0.0.1:{self.back}", manifest=manifest, stop_seconds=5)
            await self.listener.start()
            await self.connected()
            if self.stopping.is_set():
                return
            say("\n".join(self.where(manifest)))
            if self.ready:
                self.tell_ready(manifest)
            await self.watch(text)
        finally:
            await self.end()

    async def watch(self, text: str) -> None:
        """Until it is stopped: its manifest, its process and its tunnel."""
        silent = 0.0
        while not await self.stopped_in(LOOK):
            if (code := self.started(self.process).poll()) is not None:
                raise Problem(f"the process of {self.name} ended by itself ({code}): why, above")
            with contextlib.suppress(OSError):               # being written now
                if (now := self.manifest()) != text:
                    text = now
                    await self.changed(now)
            silent = 0 if self.started(self.listener).connected else silent + LOOK
            if silent >= WHY:
                silent = 0
                await self.why_silent()

    async def why_silent(self) -> None:
        """Its tunnel has been closed for a while: over, if queve no longer has it; if not, what queve says."""
        try:
            await self.ask("GET")
        except Refused as e:
            if e.status in (401, 404):
                self.registered = False
                raise Problem(f"{self.name} is no longer in {self.queve}: {e}") from None
        except Problem as e:
            say(f"    {e}")

    async def changed(self, text: str) -> None:
        try:
            manifest = tomllib.loads(text)
            await self.register(text)
        except (Problem, tomllib.TOMLDecodeError) as e:
            say(f"==> The manifest of {self.name} changed, and queve keeps the one before: {e}")
            return
        self.started(self.listener).runs(manifest)
        await asyncio.to_thread(self.stop_process)
        try:
            await asyncio.to_thread(self.start_process)
            await self.healthy()
        except Problem as e:                                # its code does not go with it yet: it is read again when it changes
            if self.process is None or not self.reload:
                raise
            say(f"==> {e}")
            return
        say(f"==> The manifest of {self.name} changed: registered again")

    async def end(self) -> None:
        if self.listener is not None:
            await self.listener.stop()
        if self.registered and not self.keep:
            try:
                await self.ask("DELETE")
                say(f"==> {self.name} taken out of {self.queve}")
            except Problem as e:
                say(f"==> {self.name} was not taken out of {self.queve}: {e}. It goes when its credential expires")
        await asyncio.to_thread(self.stop_process)


async def _main(linked: Linked) -> None:
    loop, asked = asyncio.get_running_loop(), 0

    def stop():
        nonlocal asked
        asked += 1
        linked.stopping.set()
        if asked == 1:
            say(f"\n==> Stopping {linked.name}: what is in course ends, and it is taken out")
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, stop)
    with contextlib.suppress(asyncio.CancelledError):       # stopped while it waited for its name
        await linked.run()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m queve_service.standalone.linked", description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", type=Path, help="the folder of the service, with its queve-service.toml")
    parser.add_argument("--queve", default=os.environ.get("QUEVE_URL", ""), help="the address of queve")
    parser.add_argument("--port", type=int, default=0, help="the port of its process on this machine (by default, a free one)")
    parser.add_argument("--project", action="append", default=[], help="only in this project of the credential (several times)")
    parser.add_argument("--credential-file", default="", help="the file of the credential of enrolment")
    parser.add_argument("--wait", type=float, default=0, help="seconds to wait for its name, if another one has it registered")
    parser.add_argument("--keep", action="store_true", help="leave it registered at the end")
    parser.add_argument("--noreload", action="store_true", help="do not read the code again when it changes")
    parser.add_argument("--ready", default="", help=argparse.SUPPRESS)
    parser.add_argument("--calls", default="", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not args.queve:
        parser.error("the address of queve: --queve or QUEVE_URL")
    folder = args.folder.resolve()
    logging.basicConfig(level="WARNING", format="    %(message)s")
    try:
        if not (folder / MANIFEST).is_file():
            raise Problem(f"{folder} has no {MANIFEST}: it is not a service")
        credential = credential_of(folder.name, args.credential_file)
        asyncio.run(_main(Linked(folder, args.queve, credential, port=args.port, projects=args.project, wait=args.wait,
                                 keep=args.keep, reload=not args.noreload, ready=args.ready, calls=args.calls)))
    except (Problem, tomllib.TOMLDecodeError) as e:
        print(f"==> {e}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
