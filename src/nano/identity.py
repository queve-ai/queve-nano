"""Projects and people in Keycloak, which decides who belongs to each project.

The account of `nano` can manage groups and their members. It cannot edit people, their
passwords or their roles (see `config/keycloak/nano-realm.json`).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import httpx2

from nano.settings import Settings

PAGE = 100
ROOT = "projects"
OWNERS = "owners"


@dataclass(frozen=True)
class Person:
    id: str
    email: str
    enabled: bool


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    budget: float
    models: tuple[str, ...]
    labels: tuple[str, ...]
    people: tuple[Person, ...] = ()


def attributes(project: Project) -> dict[str, list[str]]:
    return {
        "name": [project.name],
        "budget": [str(project.budget)],
        "models": list(project.models),
        "labels": list(project.labels),
    }


class Identity:
    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client

    async def pages(self, path: str, **options: str) -> list[dict[str, Any]]:
        """All the pages of a list."""
        found: list[dict[str, Any]] = []
        while True:
            page = {"first": str(len(found)), "max": str(PAGE)}
            answer = await self.client.get(path, params={**options, **page})
            answer.raise_for_status()
            items = answer.json()
            found += items
            if len(items) < PAGE:
                return found

    async def people(self) -> dict[str, Person]:
        """Everybody who has signed in at least once."""
        return {user["id"]: as_person(user) for user in await self.pages("users")}

    async def person(self, email: str) -> Person | None:
        people = await self.pages("users", email=email, exact="true")
        return as_person(people[0]) if people else None

    async def root(self) -> str:
        """The group with all the projects."""
        answer = await self.client.get(f"group-by-path/{ROOT}")
        answer.raise_for_status()
        return str(answer.json()["id"])

    async def children(self, group: str) -> list[dict[str, Any]]:
        return await self.pages(f"groups/{group}/children", briefRepresentation="false")

    async def projects(self) -> list[Project]:
        return [await self.read(group) for group in await self.children(await self.root())]

    async def read(self, group: dict[str, Any]) -> Project:
        values = group.get("attributes", {})
        members = await self.pages(f"groups/{group['id']}/members")
        for child in await self.children(group["id"]):
            if child["name"] == OWNERS:
                members += await self.pages(f"groups/{child['id']}/members")
        return Project(
            id=group["name"],
            name=values.get("name", [group["name"]])[0],
            # A group made by hand cannot spend until somebody gives it a budget.
            budget=float(values.get("budget", ["0"])[0]),
            models=tuple(values.get("models", [])),
            labels=tuple(values.get("labels", [])),
            people=tuple({member["id"]: as_person(member) for member in members}.values()),
        )

    async def create(self, project: Project, owners: list[Person]) -> None:
        body = {"name": project.id, "attributes": attributes(project)}
        answer = await self.client.post(f"groups/{await self.root()}/children", json=body)
        if answer.status_code == HTTPStatus.CONFLICT:
            message = f"The project {project.id} already exists."
            raise ValueError(message)
        answer.raise_for_status()
        group = answer.json()["id"]
        answer = await self.client.post(f"groups/{group}/children", json={"name": OWNERS})
        answer.raise_for_status()
        for owner in owners:
            path = f"users/{owner.id}/groups/{answer.json()['id']}"
            (await self.client.put(path, json={})).raise_for_status()


def as_person(user: dict[str, Any]) -> Person:
    return Person(user["id"], user.get("email", "").lower(), user["enabled"])


@asynccontextmanager
async def connect(settings: Settings) -> AsyncIterator[Identity]:
    """With a token that lasts minutes: each synchronization asks for its own."""
    url = settings.identity_url
    async with httpx2.AsyncClient(timeout=30) as client:
        answer = await client.post(
            f"{url}/realms/nano/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": "nano",
                "client_secret": settings.identity_secret,
            },
        )
        answer.raise_for_status()
        token = answer.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(
        base_url=f"{url}/admin/realms/nano/", headers=headers, timeout=30
    ) as client:
        yield Identity(client)
