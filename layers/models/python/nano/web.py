"""The service of a part: its routes, and what it does periodically."""

import asyncio
import contextlib
import logging
import signal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from nano.database import Pool, create_pool, migrate
from nano.part import Part, load
from nano.settings import Settings

log = logging.getLogger("nano")


async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "version": version("nano")})


async def work(name: str, part: Part, settings: Settings, pool: Pool) -> None:
    """In an upgrade there are two containers: the new one waits here for the old one to leave."""
    try:
        async with pool.connection() as connection:
            await connection.execute("SELECT pg_advisory_lock(hashtext(%s))", (name,))
            log.info("The part %s works", name)
            async with asyncio.TaskGroup() as group:
                for task in part.tasks:
                    group.create_task(task(settings, pool))
    except Exception:
        log.exception("The part %s stops, and Docker starts it again", name)
        signal.raise_signal(signal.SIGTERM)


def create_app(name: str) -> Starlette:
    part = load(name)

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        settings = part.settings()
        pool = create_pool(settings.database_url)
        async with pool, httpx2.AsyncClient(base_url=settings.gateway_url, timeout=30) as gateway:
            await migrate(pool, name, part.migrations)
            app.state.settings, app.state.pool, app.state.gateway = settings, pool, gateway
            working = asyncio.create_task(work(name, part, settings, pool))
            yield
            working.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await working

    return Starlette(
        routes=[Route("/healthz", health), *part.routes],
        exception_handlers=dict(part.errors),
        lifespan=lifespan,
    )
