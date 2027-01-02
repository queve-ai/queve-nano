"""Which models can answer now, for `catalogue.py`, which says it.

A model is installed while it is in LiteLLM, and its machines may be off, paused or lent. The ones
of a node are paused in LiteLLM by the platform. Of the others, which the administrator has added
with an address, nobody says anything: here it is seen whether that address takes connections.

Each process of LiteLLM looks by itself, and remembers since when a model does not answer.
"""

import asyncio
import contextlib
import time
from typing import Any
from urllib.parse import urlsplit

from litellm.proxy import proxy_server

EVERY = 15
WAIT = 3
Row = dict[str, Any]


class Watch:
    def __init__(self) -> None:
        self.closed: set[str] = set()  # the addresses that take no connections
        self.since: dict[str, float] = {}  # since when each model has nobody
        self.task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.get_running_loop().create_task(self.repeat())

    async def repeat(self) -> None:
        while True:
            await asyncio.sleep(EVERY)
            with contextlib.suppress(Exception):  # the next time
                await self.look()

    async def look(self) -> None:
        found = everything()
        addresses = {where for item in found if (where := address(item))}
        answers = await asyncio.gather(*(takes(where) for where in addresses))
        self.closed = {where for where, well in zip(addresses, answers, strict=True) if not well}
        now = time.time()
        names = {item["model_name"] for item in found}
        gone = {
            name
            for name in names
            if not self.available([item for item in found if item["model_name"] == name])
        }
        self.since = {name: self.since.get(name, now) for name in gone}

    def available(self, deployments: list[Row]) -> bool:
        """Whether one of its machines can answer."""
        return any(
            not (item.get("model_info") or {}).get("blocked") and address(item) not in self.closed
            for item in deployments
        )


def everything() -> list[Row]:
    router = proxy_server.llm_router
    return list((router.get_model_list() if router else None) or [])


def installed(name: str) -> list[Row]:
    """The machines of a model, by the name that is asked."""
    router = proxy_server.llm_router
    alias = ((router.model_group_alias if router else None) or {}).get(name)
    exact = (alias["model"] if isinstance(alias, dict) else alias) or name
    return [item for item in everything() if item["model_name"] == exact]


def address(deployment: Row) -> str | None:
    """Where a model added by hand is. Not if its node says how it is, or if it is of another
    platform."""
    info = deployment.get("model_info") or {}
    base = str((deployment.get("litellm_params") or {}).get("api_base") or "")
    return base if base and not info.get("node") and not info.get("connection") else None


async def takes(where: str) -> bool:
    try:
        found = urlsplit(where)
        port = found.port or (443 if found.scheme == "https" else 80)
        async with asyncio.timeout(WAIT):
            _, writer = await asyncio.open_connection(found.hostname, port)
        writer.close()
    except (OSError, ValueError):  # also when it takes too long
        return False
    return True


watch = Watch()
