"""The tests of the chat run twice (scripts/service-dev.sh test): alone, in the standalone mode of the SDK, on the
double of queve (the fixture queve, with more people and projects and its events) and the API of agentplugins
programmed on it (fakes.AgentPlugins); and installed in queve, only the files test_in_queve*.py, which look at what
queve puts around the chat (its keys and the door, the names of the projects, the registries and the administration of
the portal, the real API of agentplugins). In both, the fake LibreChat of fakes.py replaces its adapter
(chat/integration/), and the portal takes it from here too (portal/conftest.py). docs/service-development-guide.md, 8."""

import importlib.util

import pytest

from .fakes import AgentPlugins, LibreChatAgentsApi, install

INSTALLED = importlib.util.find_spec("projects") is not None


def pytest_ignore_collect(collection_path, config):
    if collection_path.suffix != ".py" or not collection_path.name.startswith("test_"):
        return None
    in_queve = collection_path.name.startswith("test_in_queve")
    return True if in_queve != INSTALLED else None


@pytest.fixture(autouse=True)
def _librechat(monkeypatch):
    """No test talks to LibreChat nor to its database (the same fixture as the one of portal/conftest.py, which it
    replaces here)."""
    return install(monkeypatch)


@pytest.fixture(autouse=True)
def fake_chat(_librechat):
    return _librechat[0]


@pytest.fixture(autouse=True)
def fake_skills_chat(_librechat):
    return _librechat[1]


@pytest.fixture
def agents_api(monkeypatch):
    """The agents API of LibreChat (chat.served._post)."""
    fake = LibreChatAgentsApi()
    monkeypatch.setattr("chat.served._post", fake)
    return fake


@pytest.fixture
def plugins(queve):
    """The API of agentplugins on the double, with its feature on."""
    queve.feature("agentplugins")
    return AgentPlugins(queve)
