"""The administration of LiteLLM, through its API."""

import asyncio
from collections.abc import AsyncIterator, Collection
from contextlib import asynccontextmanager
from typing import Any

import httpx2

from nano.settings import Settings

PAGE = 100
Row = dict[str, Any]


class Gateway:
    """The administration of LiteLLM."""

    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def get(self, path: str, **options: str) -> Any:
        return (await self.client.get(path, params=options)).raise_for_status().json()

    async def post(self, path: str, body: Row, allow: Collection[int] = ()) -> None:
        answer = await self.client.post(path, json=body)
        if answer.status_code not in allow:
            answer.raise_for_status()

    async def pages(self, path: str, name: str, **options: str) -> list[Row]:
        found: list[Row] = []
        page = pages = 1
        while page <= pages:
            answer = await self.client.get(path, params={**options, "page": str(page)})
            content = answer.raise_for_status().json()
            found += content[name]
            page, pages = page + 1, content["total_pages"]
        return found

    async def team(self, name: str) -> Row | None:
        """Without its keys, that can be thousands and that `/team/info` always gives."""
        found = await self.pages("/v2/team/list", "teams", team_id=name)
        team = next((team for team in found if team["team_id"] == name), None)
        return team and {**team, "spend": await self.spent("project", name, team["spend"])}

    async def spent(self, of: str, name: str, known: float | None) -> float:
        """Now: in what LiteLLM says of a project or of a person in it, `known`, the last minute is
        missing. See `credit.py`."""
        answer = await self.get("/api/v1/spent", of=of, name=name, known=str(known or 0))
        spend: float = answer["spend"]
        return spend

    async def users(self) -> list[Row]:
        return await self.pages("/user/list", "users", page_size=str(PAGE))

    async def keys(self, person: str) -> list[Row]:
        options = {"user_id": person, "return_full_object": "true", "size": str(PAGE)}
        return await self.pages("/key/list", "keys", **options)

    async def project_keys(self, project: str) -> list[Row]:
        options = {"team_id": project, "return_full_object": "true", "size": str(PAGE)}
        return await self.pages("/key/list", "keys", **options)

    async def keys_of_nobody(self, project: str) -> list[Row]:
        """See `credit.py`."""
        found: list[Row] = (await self.get("/api/v1/keys-of-nobody", project=project))["keys"]
        return found

    async def info(self, person: str) -> dict[str, list[Row]]:
        """Their projects and their keys. With many projects, `/user/info` is much slower."""
        options = {"user_id": person, "page_size": str(PAGE)}
        teams, keys = await asyncio.gather(
            self.pages("/v2/team/list", "teams", **options), self.keys(person)
        )
        return {"teams": teams, "keys": keys}


@asynccontextmanager
async def administer(settings: Settings) -> AsyncIterator[Gateway]:
    headers = {"Authorization": f"Bearer {settings.gateway_key}"}
    async with httpx2.AsyncClient(
        base_url=settings.gateway_url, headers=headers, timeout=30
    ) as client:
        yield Gateway(client)
