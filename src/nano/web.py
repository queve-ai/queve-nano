"""HTTP application."""

from importlib.metadata import version

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route


async def health(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "version": version("nano")})


app = Starlette(routes=[Route("/healthz", health)])

UNUSED: int = "text"
