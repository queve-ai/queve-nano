"""A person with a browser: follows redirections and fills in the sign-in form."""

import html
import re

import pytest

from .conftest import Stack

LOGIN_FORM = re.compile(r'<form[^>]*action="([^"]+)"')


class Browser:
    def __init__(self, stack: Stack, username: str) -> None:
        self.username = username
        self.password = stack.secrets["DEV_USER_PASSWORD"]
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
            assert "/realms/organization/" in action, "Not the form of the external provider"
            self.passwords_typed += 1
            data = {"username": self.username, "password": self.password}
            response = self.http.post(action, data=data)
        pytest.fail("Too many redirections")

    def __enter__(self) -> "Browser":
        return self

    def __exit__(self, *_: object) -> None:
        self.http.close()
