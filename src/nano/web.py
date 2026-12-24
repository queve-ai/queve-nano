"""HTTP application."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from nano import batches
from nano.database import create_pool, migrate
from nano.settings import Settings


async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "version": version("nano")})


@asynccontextmanager
async def lifespan(app: Starlette) -> AsyncIterator[None]:
    if "DATABASE_URL" not in os.environ:  # only the health check
        yield
        return
    settings = Settings()
    pool = create_pool(settings.database_url)
    async with pool, httpx2.AsyncClient(base_url=settings.gateway_url, timeout=30) as gateway:
        await migrate(pool)
        app.state.settings, app.state.pool, app.state.gateway = settings, pool, gateway
        yield


app = Starlette(
    routes=[Route("/healthz", health), *batches.ROUTES],
    exception_handlers={HTTPException: batches.show_error},
    lifespan=lifespan,
)
