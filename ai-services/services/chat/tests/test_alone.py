"""The chat alone, on the double of queve of the SDK (the fixture queve), without queve nor LibreChat: what it
decides by itself with what the double answers (its project and its person). What it does with LibreChat, alone too,
against its fake (fakes.py), is in test_api.py, test_groups.py and test_purge.py."""

import pytest
from django.conf import settings

from chat import access, served

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def double(queve):
    """Every test on the double of queve of the SDK."""
    return queve


def test_the_names_of_the_model_of_the_chat_of_a_project():
    asked = served.parse("chat/Fisica+skill:Resumir+mcp:wiki+model:llm-chat",
                         {"skills": ["traducir"], "tools": [{"type": "mcp", "server_label": "Wiki"}]})
    assert (asked.ref, asked.skills, asked.mcp, asked.model) == ("fisica", ["resumir", "traducir"], ["wiki"],
                                                                 "llm-chat")
    for wrong in ("chat/", "otro/fisica", "chat/fisica+nada:x", "chat/fisica+model:a+model:b"):
        with pytest.raises(served.Invalid):
            served.parse(wrong)
    with pytest.raises(served.Invalid):
        served.parse("chat/fisica", {"tools": [{"type": "function", "name": "f"}]})


def test_who_may_use_the_chat_is_asked_to_the_sdk(queve):
    """The person of the double is an active member of its project, which offers the chat (the service that runs);
    nobody is a member of a project that is not there."""
    project = access.info(settings.STANDALONE_PROJECT)
    assert project is not None and project.offers(access.CHAT)
    assert access.info(project) is project                          # a Project of the SDK is not read again
    assert access.may_use(project, settings.STANDALONE_PERSON)
    assert not access.may_use(project, "otra-persona")
    assert access.info("0000000009") is None and not access.may_use("0000000009", settings.STANDALONE_PERSON)


def test_the_identity_of_a_person_in_the_chat_of_a_project(queve):
    """One per project and person, asked to queve (federated-identity@1): the same each time, and none for whom queve
    does not allow; it goes when the chat forgets it."""
    from chat.sdk import service

    who = service.identities.identity(settings.STANDALONE_PROJECT, settings.STANDALONE_PERSON)
    assert who is not None and who.subject == settings.STANDALONE_PERSON
    assert access.identity(settings.STANDALONE_PROJECT, settings.STANDALONE_PERSON) == who
    assert service.identities.identity(settings.STANDALONE_PROJECT, "otra-persona") is None
    service.identities.delete(who)
    assert access.identity(settings.STANDALONE_PROJECT, settings.STANDALONE_PERSON) is None


def test_the_last_project_of_each_person_is_kept_by_the_chat():
    assert access.last("persona-1") == ""
    access.remember("persona-1", settings.STANDALONE_PROJECT)
    assert access.last("persona-1") == settings.STANDALONE_PROJECT


def test_what_it_registers_is_what_its_manifest_declares():
    """Its events, its periodic tasks, its contribution, its call back of an inactive person and its served models:
    queve calls back only what the manifest declares, and the chat answers all of it."""
    from queve_service.capabilities import manifest_of

    from chat import hooks  # noqa: F401  (registers the calls back)
    from chat.sdk import receiver

    assert receiver.problems(manifest_of("chat")) == []


def test_its_button_in_the_services_of_the_project(queve, monkeypatch):
    """Its button in «Servicios IA», by its contribution as the other services (docs/design/custom-services.md,
    4.2.3): its models, what it carries and its web search; none where the project does not offer it."""
    from chat import carried, hooks

    monkeypatch.setattr(carried, "chat_extras", lambda project: ["2 habilidades"])
    queve.open_project("0000000611", "Física", services=["chat", "web-search"], models=["llm-chat", "llm-reasoning"])
    assert hooks.service_buttons("0000000611", "", False) == [
        {"id": "chat", "title": "Chat", "page": "shell_chat",
         "note": "llm-chat, llm-reasoning · 2 habilidades · con búsqueda web"}]
    queve.open_project("0000000612", "Otro", services=["documents"])
    assert hooks.service_buttons("0000000612", "", False) == []
