"""A person with a browser: follows redirections and fills in the sign-in form."""

import html
import json
import re
import uuid
from typing import Any

import pytest

from .conftest import Stack

LOGIN_FORM = re.compile(r'<form[^>]*action="([^"]+)"')


class Browser:
    def __init__(self, stack: Stack, username: str) -> None:
        self.username = username
        self.realm = stack.realm
        self.password = stack.secrets.get("DEV_USER_PASSWORD", "")
        self.http = stack.client()
        self.passwords_typed = 0

    def open(self, url: str, destination: str, params: dict[str, str] | None = None) -> str:
        """Open an address, sign in if asked to, and return the address of arrival."""
        response = self.http.get(url, params=params)
        for _ in range(12):
            location = response.headers.get("location", "")
            if location.startswith(destination):
                return str(location)
            if response.is_redirect:
                response = self.http.get(location)
                continue
            form = LOGIN_FORM.search(response.text)
            assert form, "Not a sign-in form"
            action = html.unescape(form[1])
            assert f"/realms/{self.realm}/" in action, "Not the form of the provider"
            self.passwords_typed += 1
            data = {"username": self.username, "password": self.password}
            response = self.http.post(action, data=data)
        pytest.fail("Too many redirections")

    def __enter__(self) -> "Browser":
        return self

    def __exit__(self, *_: object) -> None:
        self.http.close()


class Chat:
    """The web chat, used by one person."""

    def __init__(self, stack: Stack, username: str) -> None:
        self.model = stack.model
        self.browser = Browser(stack, username)
        self.http = self.browser.http
        # The chat rejects programs.
        self.http.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Firefox/140.0"
        # The sign-in ends in the root of the platform.
        callback = f"{stack.base_url}/oauth/openid/callback"
        arrival = self.browser.open("/oauth/openid", callback)
        self.http.get(arrival)
        session = self.http.post("/api/auth/refresh").json()
        self.user: dict[str, Any] = session["user"]
        self.http.headers["Authorization"] = f"Bearer {session['token']}"

    def send(self, text: str) -> dict[str, Any]:
        """Send a message in a new conversation and return the content of the answer."""
        message = {
            "text": text,
            "messageId": str(uuid.uuid4()),
            "parentMessageId": "00000000-0000-0000-0000-000000000000",
            "conversationId": None,
            "isCreatedByUser": True,
            "endpoint": "Models",
            "endpointType": "custom",
            "model": self.model,
            "max_tokens": 16,
        }
        started = self.http.post("/api/agents/chat/Models", json=message)
        started.raise_for_status()
        stream = self.http.get(f"/api/agents/chat/stream/{started.json()['streamId']}")
        events = [line[6:] for line in stream.text.splitlines() if line.startswith("data: {")]
        final = json.loads(events[-1])
        assert final["final"]
        content: dict[str, Any] = final["responseMessage"]["content"][0]
        return content
