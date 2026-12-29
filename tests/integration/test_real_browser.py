"""With a real browser, for what the pages do by themselves: the other tests do not run it."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, expect, sync_playwright

from .conftest import ROOT, Stack

# The worker of the chat waits a second and a half for the answer of each page.
WORKER_SECONDS = 6


@pytest.fixture(scope="module")
def chromium() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        # The certificate is of the platform. The option of the context is not enough for the
        # workers, and without them the test would pass with the fault.
        browser = playwright.chromium.launch(args=["--ignore-certificate-errors"])
        yield browser
        browser.close()


def test_the_first_visit_is_to_the_chat(stack: Stack, chromium: Browser) -> None:
    """Nobody types their password in less than the time that the chat takes to be installed."""
    page = chromium.new_context(locale="en").new_page()
    page.goto(stack.base_url)
    name = page.locator("#username")
    name.fill("alice")
    page.wait_for_timeout(WORKER_SECONDS * 1000)
    assert page.context.service_workers, "The browser did not install the worker"
    expect(name).to_have_value("alice")
    page.locator("#password").fill(stack.secrets["DEV_USER_PASSWORD"])
    page.locator("#kc-login").click()
    expect(page.locator("#prompt-textarea")).to_be_visible(timeout=60_000)
    # The chat loads its first page twice, and the browser cancels some requests.
    assert "session_state=" not in stack.compose("logs", "web", "caddy")


def test_the_file_of_the_chat_that_is_replaced(stack: Stack) -> None:
    """If a new version changes it, ours has to change too."""
    command = ["run", "--rm", "--no-deps", "--entrypoint", "cat", "chat-address"]
    original = stack.compose(*command, "/app/client/dist/sw-heal.js")
    ours = (ROOT / "editions/ai-services/chat/librechat/sw-heal.js").read_text(encoding="utf-8")
    start = "const PING_TYPE"
    lines = ours[ours.index(start) :].splitlines()
    assert [line for line in lines if "OTHERS" not in line] == original[
        original.index(start) :
    ].splitlines()
