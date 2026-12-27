"""HTTP application."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
from nano_batches import batches
from nano_nodes import owners
from nano_web import pages, people
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from nano import metrics
from nano.database import create_pool, migrate
from nano.settings import Settings


async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "version": version("nano")})


async def sign_in(request: Request) -> Response:
    """The entry point asks for it before the chat receives a person who has signed in.

    They enter even if it fails: the worker creates their personal project later.
    """
    try:
        await people.welcome_recent(request.app.state.settings, request.app.state.pool)
    except httpx2.HTTPError as problem:
        logging.getLogger("nano.people").error("The welcome failed: %s", problem)
    return Response(status_code=204)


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
    routes=[
        Route("/healthz", health),
        Route("/internal/sign-in", sign_in),
        *metrics.ROUTES,
        *owners.ROUTES,
        *pages.ROUTES,
        *batches.ROUTES,
    ],
    exception_handlers={HTTPException: batches.show_error},
    lifespan=lifespan,
)
