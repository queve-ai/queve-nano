"""The owner of a machine takes it back from the machine itself, without an administrator."""

import base64
import binascii
import hmac
import logging

import httpx2
from nano.database import Pool
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from nano_nodes import managed, nodes
from nano_nodes.nodes import Row
from nano_nodes.settings import Settings

WAIT_SECONDS = 600  # for the answers in progress


async def of_its_machine(request: Request) -> list[Row]:
    """The nodes of the machine that asks, or none if its password is wrong."""
    state = request.app.state
    try:
        text = base64.b64decode(request.headers["Authorization"].removeprefix("Basic ")).decode()
    except (KeyError, binascii.Error, UnicodeDecodeError):
        return []
    name, _, password = text.partition(":")
    found = [n for n in await nodes.read(state.settings, state.pool) if n["machine"] == name]
    known = next((node["password"] for node in found if node["name"] == name), "")
    return found if known and hmac.compare_digest(known.encode(), password.encode()) else []


async def set_taken(settings: Settings, pool: Pool, found: list[Row], *, taken: bool) -> None:
    async with pool.connection() as connection:
        ids = [node["id"] for node in found]
        await connection.execute("UPDATE nodes SET taken = %s WHERE id = ANY(%s)", (taken, ids))
    await nodes.follow(settings, pool)


async def take(request: Request) -> PlainTextResponse:
    settings, pool = request.app.state.settings, request.app.state.pool
    found = await of_its_machine(request)
    if not found:
        return PlainTextResponse("The password of the node is wrong.\n", 401)
    await set_taken(settings, pool, found, taken=True)
    said = "The machine is yours.\n"
    try:
        for node in found:
            if node["present"]:
                try:
                    await nodes.wait_for_answers(settings, pool, node, WAIT_SECONDS)
                except ValueError as problem:  # it is their machine: it does not wait more
                    said = f"{node['name']}: {problem}\n{said}"
            if node["managed"]:
                async with managed.connect(settings) as komodo:
                    if await komodo.exists(managed.stack_name(node["name"])):
                        await managed.stop(komodo, node["name"])
                await nodes.forget(pool, node)
    except (ValueError, httpx2.HTTPError) as problem:
        logging.getLogger("nano.nodes").error("Its owner could not take it: %s", problem)
        return PlainTextResponse("Its engine could not be stopped. Stop its container.\n", 502)
    return PlainTextResponse(said)


async def give_back(request: Request) -> PlainTextResponse:
    settings, pool = request.app.state.settings, request.app.state.pool
    found = await of_its_machine(request)
    if not found:
        return PlainTextResponse("The password of the node is wrong.\n", 401)
    await set_taken(settings, pool, found, taken=False)
    again = [n for n in found if n["managed"] and n["taken"] and n["open"] and not n["paused"]]
    try:
        for node in again:
            async with managed.connect(settings) as komodo:
                if await komodo.exists(managed.stack_name(node["name"])):
                    await managed.deploy(komodo, node["name"])
    except (ValueError, httpx2.HTTPError) as problem:
        logging.getLogger("nano.nodes").error("The engines did not start: %s", problem)
        return PlainTextResponse("Its engine did not start: tell the administrator.\n", 502)
    return PlainTextResponse("The platform uses the machine again. Thank you.\n")


ROUTES = [
    Route("/nodes/take", take, methods=["POST"]),
    Route("/nodes/return", give_back, methods=["POST"]),
]
