import asyncio
import functools

import httpx2
import pytest
from nano_web.people import read_people
from nano_web.settings import Settings


@pytest.fixture
def settings(monkeypatch):
    for name in ("DATABASE_URL", "LITELLM_MASTER_KEY", "NANO_CLIENT_SECRET", "BASE_URL"):
        monkeypatch.setenv(name, "x")
    for name in ("NANO_ENCRYPTION_KEY", "NANO_BATCH_TOKEN", "NANO_SERVICE_TOKEN"):
        monkeypatch.setenv(name, "x")
    return Settings(identity_url="http://keycloak")


def test_the_account_of_nano_is_not_a_person(settings, monkeypatch):
    """Keycloak hides it in the whole list, but not in a search by date."""
    users = [
        {"id": "1", "username": "ann", "email": "Ann@example.org", "enabled": True},
        {"id": "2", "username": "service-account-nano", "enabled": True},
    ]

    def answer(request):
        body = users if request.url.path.endswith("/users") else {"access_token": "t"}
        return httpx2.Response(200, json=body)

    client = functools.partial(httpx2.AsyncClient, transport=httpx2.MockTransport(answer))
    monkeypatch.setattr("nano_web.people.httpx2.AsyncClient", client)
    people = asyncio.run(read_people(settings, createdAfter="0"))
    assert [person.email for person in people.values()] == ["ann@example.org"]
