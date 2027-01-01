"""The API of agentplugins that the chat asks alone (fakes.AgentPlugins, on the double of queve) against the real one,
installed in queve with the chat (agentplugins/peers.py: its plugins and its platform): every field of the fake, at any
depth, is in the real answer, and the real one has no field that the fake lacks. If it fails, fakes.AgentPlugins has to
change (docs/service-development-guide.md, 8)."""

import pytest

from agentplugins import plugins as real
from agentplugins.models import McpServer, Skill
from chat.tests.fakes import AgentPlugins
from tests.conftest import open_project

pytestmark = pytest.mark.django_db


def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items() if not k.startswith("$")} | \
            {k: "str" for k in value if k.startswith("$")}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    return "number" if isinstance(value, (int, float)) and not isinstance(value, bool) else type(value).__name__


def test_the_fake_of_agentplugins_answers_as_agentplugins(queve, settings):
    settings.CONNECTOR_DOMAINS = ["example.org"]
    project = open_project(name="Programación")
    Skill.objects.create(project_id=project.slug, name="corregir", title="Corregir", description="Corrige.",
                         instructions="Lee el código.")
    McpServer.objects.create(project_id=project.slug, name="Laboratorio", description="Da el código.",
                             url="https://lab.example.org/mcp")
    from agentplugins.sdk import service

    found = service.api().project(project.slug)
    genuine = {"plugin": real.plugin_of(found), "platform": real.platform()}
    queve.open_project("0000000101", "Programación", services=["chat", "skills", "connectors"])
    fake = AgentPlugins(queve)
    fake.add_skill("0000000101", "corregir", "Corregir", "Corrige.", "Lee el código.")
    fake.add_server("0000000101", "Laboratorio", "https://lab.example.org/mcp", "Da el código.")
    mine = {"plugin": fake.plugin_of("0000000101"),
            "platform": queve.peers[("agentplugins", "GET", "platform")][0]({})}
    assert shape(mine) == shape(genuine)
    assert genuine["plugin"]["offered"] == mine["plugin"]["offered"]
