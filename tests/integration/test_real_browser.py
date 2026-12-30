"""With a real browser, for what the pages do by themselves: the other tests do not run it."""

import contextlib
from collections.abc import Iterator
from urllib.parse import urlencode

import pytest
from playwright.sync_api import Browser, Error, Page, expect, sync_playwright

from .conftest import ROOT, Stack
from .test_applications import CALLBACK, CHALLENGE, Application, Nano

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


def visit(page: Page, address: str) -> None:
    """Again if Docker creates a network meanwhile, that cancels what the browser is loading."""
    try:
        page.goto(address)
    except Error as error:
        if "ERR_NETWORK_CHANGED" not in str(error):
            raise
        page.goto(address)


def test_the_first_visit_is_to_the_chat(stack: Stack, chromium: Browser) -> None:
    """Nobody types their password in less than the time that the chat takes to be installed."""
    page = chromium.new_context(locale="en").new_page()
    visit(page, stack.base_url)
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


def test_an_application_that_is_not_trusted(
    stack: Stack, chromium: Browser, nano: Nano, name: str
) -> None:
    """Each person accepts it, once, and again if it can spend somewhere else."""
    application = Application(
        stack, nano, f"third-{name}", "--third-party", "--projects", "personal"
    )
    issuer = f"{stack.base_url}/auth/realms/nano/protocol/openid-connect"
    options = {
        "client_id": application.name, "response_type": "code", "scope": "openid profile email",
        "redirect_uri": CALLBACK, "code_challenge": CHALLENGE, "code_challenge_method": "S256",
    }  # fmt: skip

    def enter(page: Page, button: str = "") -> tuple[str, str]:
        """What it asks, if it asks, and where the person returns after pressing that button."""
        asked = ""
        with page.expect_request(lambda request: request.url.startswith(CALLBACK)) as returned:
            # The application does not exist, so its page ends in an error.
            with contextlib.suppress(Error):
                page.goto(f"{issuer}/auth?{urlencode(options)}")
            if page.locator("#username").count():
                page.locator("#username").fill("bob")
                page.locator("#password").fill(stack.secrets["DEV_USER_PASSWORD"])
                page.locator("#kc-login").click()
            if button:
                page.locator(f"[name={button}]").wait_for()
                asked = page.locator("body").inner_text()
                page.locator(f"[name={button}]").click()
        return asked, returned.value.url

    try:
        page = chromium.new_context(locale="es").new_page()
        asked, url = enter(page, "cancel")
        assert f"{name} (notes.example.org) quiere usar tu cuenta" in asked
        assert "de tu proyecto personal" in asked
        assert "error=access_denied" in url
        assert "code=" in enter(page, "accept")[1]
        assert "code=" in enter(page)[1]  # not again
        application.register("--projects", "all")
        asked, url = enter(page, "accept")
        assert "de todos tus proyectos" in asked
        application.register("--projects", "personal", "--trusted")
        assert "code=" in enter(page)[1]
    finally:
        application.remove()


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
