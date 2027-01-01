"""A PostgreSQL for the container of the services: a database of its own in the server that `integration` keeps (scripts/test.sh), if it is
there; or else a server as that of its Compose (container/compose.yaml), with its image and its script, in memory."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator

import psycopg
import yaml

from people import CONTAINER

class Loader(yaml.SafeLoader):
    """Of a Compose, with what only Compose knows (`!override`, `!reset`), which says nothing of the database."""


Loader.add_multi_constructor("!", lambda loader, tag, node: None)

PASSWORD, KEPT = "ofthetests", "queve-integration-db"


def _docker(*args: str, **more) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, **more)
    if done.returncode:
        raise RuntimeError(f"docker {args[0]}: {done.stderr.strip()[-600:]}")
    return done.stdout


def _start(name: str, *args: str) -> None:
    """In a port that is free. The other tests look for theirs at the same time, and one may take it first."""
    for again in (True, True, False):
        try:
            _docker("run", "-d", "--name", name, *args)
            return
        except RuntimeError as e:
            if not again or not any(text in str(e) for text in ("address already in use", "port is already allocated")):
                raise
            subprocess.run(["docker", "rm", "--force", name], capture_output=True)


def _port(name: str) -> int:
    return int(_docker("port", name, "5432").splitlines()[0].rsplit(":", 1)[1])


@contextlib.contextmanager
def kept() -> Iterator[str]:
    """As database.sh makes it: a user without power over the server, and the extension made by the administrator."""
    name = f"adapter_{uuid.uuid4().hex[:8]}"
    server = f"host=127.0.0.1 port={_port(KEPT)} user=postgres password=integration connect_timeout=5"
    with psycopg.connect(server, autocommit=True) as db:
        db.execute(f"CREATE ROLE {name} LOGIN NOSUPERUSER PASSWORD '{PASSWORD}'")
        try:
            db.execute(f"CREATE DATABASE {name} OWNER {name}")
            with psycopg.connect(f"{server} dbname={name}", autocommit=True) as own:
                own.execute("CREATE EXTENSION vector")
            yield f"postgresql://{name}:{PASSWORD}@127.0.0.1:{_port(KEPT)}/{name}"
        finally:
            db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            db.execute(f"DROP ROLE {name}")


@contextlib.contextmanager
def own() -> Iterator[str]:
    spec = yaml.load((CONTAINER / "compose.yaml").read_text(), Loader)["services"]["database"]      # noqa: S506 - it is a SafeLoader
    name = f"queve-adapter-tests-{uuid.uuid4().hex[:8]}"
    try:
        _start(name, "-e", f"POSTGRES_PASSWORD={PASSWORD}", "-p", "127.0.0.1::5432", "--tmpfs", "/var/lib/postgresql/data",
                "-v", f"{CONTAINER / 'database.sh'}:/docker-entrypoint-initdb.d/10-services.sh:ro", spec["image"], "-c", "fsync=off")
        ready = spec["healthcheck"]["test"][1].split()
        for _ in range(120):
            if subprocess.run(["docker", "exec", name, *ready], capture_output=True).returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise AssertionError(_docker("logs", name))
        yield f"postgresql://services:{PASSWORD}@127.0.0.1:{_port(name)}/services"
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


def postgresql() -> contextlib.AbstractContextManager[str] | None:
    """Its address, for SERVICE_DATABASE_URL; None without Docker."""
    if shutil.which("docker") is None or subprocess.run(["docker", "info"], capture_output=True).returncode:
        return None
    running = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", KEPT], capture_output=True, text=True).stdout.strip()
    return kept() if running == "true" else own()
