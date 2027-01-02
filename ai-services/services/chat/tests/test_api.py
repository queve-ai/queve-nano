"""The chat of each project by the API compatible with OpenAI (chat/served.py, chat/agents.py; docs/design/
custom-services.md, 4.16), alone: on the double of queve (its projects, their members and their tokens of context, as
the door sends them) with the API of agentplugins programmed on it, and the fake LibreChat (fakes.py). The names of the
models, who can ask them, the user and the key of LibreChat of the person, the agent of each combination, the answer of
LibreChat whole and by parts, and the life of the agents. What queve decides around it (its keys, the door, the names
of the projects) is in test_in_queve_api.py."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from chat import agents, conf, librechat, served
from chat.models import AgentsKey, ChatAgent, PlatformChatSkill

pytestmark = pytest.mark.django_db
HELLO = [{"role": "user", "content": "Hola"}]
P, OTHER = "0000000101", "0000000102"
EVERYTHING = ["chat", "skills", "connectors"]


@pytest.fixture(autouse=True)
def on(settings, monkeypatch):
    settings.CONNECTOR_DOMAINS = ["example.org"]
    monkeypatch.setenv("CHAT_JWT_SECRET", "secret")


class World:
    project, other = P, OTHER
    lead, student, mate, outsider = "sub-prof", "sub-ana", "sub-eva", "sub-luis"


@pytest.fixture
def world(queve, plugins, fake_skills_chat):
    w = World()
    queve.open_project(P, "Programación", services=EVERYTHING, api=["chat"], models=["llm-chat", "llm-reasoning"])
    queve.open_project(OTHER, "Otro", services=EVERYTHING, api=["chat"], models=["llm-chat"])
    queve.join(w.lead, P, "owner", name="Prof")
    queve.join(w.student, P, name="Ana")
    queve.join(w.mate, P, name="Eva")
    queve.join(w.outsider, OTHER, name="Luis")
    w.skill = plugins.add_skill(P, "corregir", "Corregir", "Corrige código.", "1. Lee el código.\n2. Señala el error.")
    w.lab = plugins.add_server(P, "Laboratorio", "https://lab.example.org/mcp", "Da el código.")
    assert librechat.sync_project(P)
    w.lab_name = librechat_server_name(P, w.lab)
    return w


def librechat_server_name(project, server) -> str:
    from chat import plugins as chat_plugins

    return chat_plugins.copies(project, chat_plugins.SERVER)[str(server["pk"])].chat_name


def skill_copy(project, skill) -> str:
    from chat import plugins as chat_plugins

    return chat_plugins.copies(project, chat_plugins.SKILL)[f"p:{skill['pk']}"].chat_id


def ask(client, queve, person, project, model, **body):
    """As the door: to the route of the chat, with the token of context of who asks for it."""
    return client.post("/internal/chat/v1/openai/chat/completions",
                       json.dumps({"model": model, "messages": HELLO, **body}), content_type="application/json",
                       HTTP_AUTHORIZATION=f"Bearer {queve.token_of(person, project)}")


def identity(queve, person, project=P):
    return queve.identities[(project, person)]["identity"]


# -- The names -------------------------------------------------------------------------------------------

def test_the_name_says_what_is_active_in_any_order():
    asked = served.parse("chat/programacion-1+mcp:Lab+skill:resumir+model:llm-reasoning+apply:firma+skill:corregir")
    assert (asked.ref, asked.skills, asked.apply, asked.mcp, asked.model) == (
        "programacion-1", ["corregir", "resumir"], ["firma"], ["lab"], "llm-reasoning")
    body = served.parse("chat/p1", {"skills": ["corregir"], "tools": [{"type": "mcp", "server_label": "lab"}]})
    assert (body.skills, body.mcp) == (["corregir"], ["lab"])
    for wrong in ("chat/", "chat/p1+tool:x", "chat/p1+skill:", "chat/p1+model:a+model:b", "otro/fisica",
                  "chat/fisica+nada:x"):
        with pytest.raises(served.Invalid):
            served.parse(wrong)
    with pytest.raises(served.Invalid, match="Las de la aplicación no se admiten"):
        served.parse("chat/p1", {"tools": [{"type": "function", "function": {"name": "f"}}]})


def test_the_chat_is_a_model_of_its_project_while_it_offers_it_by_api(world, queve):
    assert served.models_of(P) == [f"chat/{P}", f"chat/{P}*"]
    queve.open_project(P, "Programación", services=EVERYTHING, api=["chat"], models=["llm-chat"],
                       address="programacion-1")
    assert served.models_of(P) == ["chat/programacion-1", f"chat/{P}*", "chat/programacion-1*"]
    assert served.serves(P, world.student, "chat/programacion-1+skill:corregir")
    assert not served.serves(P, world.student, f"chat/{OTHER}")
    # Without the chat by API, or without the skills in the service (its copy in LibreChat): no chat/….
    queve.open_project(P, "Programación", services=EVERYTHING, api=[])
    assert served.models_of(P) == []
    queve.open_project(P, "Programación", services=EVERYTHING, api=["chat"])
    queve.feature("agentplugins", False)
    assert served.models_of(P) == []


# -- The answer ------------------------------------------------------------------------------------------

def test_a_member_asks_the_chat_with_its_skills_and_its_mcp_servers(client, queve, world, fake_skills_chat,
                                                                   agents_api):
    model = f"chat/{P}+skill:corregir+mcp:{world.lab['slug']}+apply:resumir"
    r = ask(client, queve, world.student, P, model)
    assert r.status_code == 200, r.content
    assert r.json()["model"] == model and r.json()["choices"][0]["message"]["content"] == "Hola"
    # Their user of the chat, created with the terms accepted, in the group of the project; and their key.
    who = identity(queve, world.student)
    chat_user = str(fake_skills_chat.chat.user_of(who)["_id"])
    assert fake_skills_chat.profiles[chat_user]["name"].startswith("Programación · ")
    group = librechat.state_of(P).group_id
    assert chat_user in fake_skills_chat.groups[group]
    key, payload = agents_api.asked[0]
    kept = AgentsKey.objects.get(subject=who)
    assert key == kept.key and fake_skills_chat.api_keys[kept.key_id]["user"] == chat_user
    # The agent of the combination, of the technical author, shared with the group to be used remotely.
    agent = ChatAgent.objects.get()
    assert payload == {"model": agent.chat_id, "messages": HELLO, "stream": False, "manualSkills": ["resumir"]}
    copy = fake_skills_chat.agents[agent.chat_id]
    assert copy["author"] == f"tech-{librechat.author_name(P)}" and copy["model"] == "llm-chat"
    assert copy["tools"] == [f"sys__all__sys_mcp_{world.lab_name}"]
    # The selection, with the skill applied always: LibreChat applies only those of the catalogue of the agent.
    resumir = PlatformChatSkill.objects.get(name="resumir").chat_id
    assert copy["skills_scope"] == "selected" and copy["skills"] == [resumir, skill_copy(P, world.skill)]
    assert fake_skills_chat.agent_shares[copy["_id"]] == {"agent": {group}, "remoteAgent": {group}}
    # The same combination again (in another order), by another member: the same agent.
    assert ask(client, queve, world.mate, P, f"chat/{P}+apply:resumir+mcp:{world.lab['slug']}+skill:corregir"
               ).status_code == 200
    assert ChatAgent.objects.count() == 1 and agents_api.asked[1][1]["model"] == agent.chat_id
    # Without anything behind: the whole catalogue of the person, no MCP server, the model of «Chat».
    assert ask(client, queve, world.student, P, f"chat/{P}+model:llm-reasoning").status_code == 200
    plain = fake_skills_chat.agents[ChatAgent.objects.latest("pk").chat_id]
    assert (plain["skills_scope"], plain["tools"], plain["model"]) == ("all", [], "llm-reasoning")


def test_by_parts_as_it_comes_with_the_name_asked_for(client, queve, world, agents_api):
    r = ask(client, queve, world.student, P, f"chat/{P}", stream=True)
    assert r["Content-Type"].startswith("text/event-stream")
    lines = [line for line in b"".join(r.streaming_content).decode().split("\n") if line.startswith("data:")]
    assert lines[-1] == "data: [DONE]"
    chunks = [json.loads(line[5:]) for line in lines[:-1]]
    assert {c["model"] for c in chunks} == {f"chat/{P}"}
    assert "".join(c["choices"][0]["delta"]["content"] for c in chunks) == "Hola"


def test_what_the_person_cannot_use_says_what_there_is(client, queve, world, fake_skills_chat, agents_api):
    r = ask(client, queve, world.student, P, f"chat/{P}+skill:magia+mcp:nada+model:llm-small")
    assert r.status_code == 400
    message = r.json()["error"]["message"]
    assert "llm-small no lo ofrece el proyecto. Los suyos: llm-chat, llm-reasoning" in message
    assert "Habilidades magia: no existe en el proyecto. Las que puedes usar: corregir, generar-preguntas" in message
    assert f"Servidores MCP nada: no existe en el proyecto. Los del proyecto: {world.lab['slug']}." in message
    assert ask(client, queve, world.student, P, f"chat/{P}+tool:x").json()["error"]["code"] == "invalid_model"
    assert ask(client, queve, world.student, P, f"chat/{OTHER}").status_code == 404
    # The personal skills: one's own, yes; those of another member, no.
    from chat.sdk import service

    for person, name in ((world.student, "mi-truco"), (world.mate, "su-truco")):
        who = service.identities.identity(P, person).identity
        found = fake_skills_chat.chat.user_of(who)
        user = found["_id"] if found else fake_skills_chat.chat.enter(who)
        fake_skills_chat.skills[f"skill-{name}"] = {"name": name, "author": user, "version": 1}
    mine = ask(client, queve, world.student, P, f"chat/{P}+skill:mi-truco")
    assert mine.status_code == 200, mine.content.decode()
    assert fake_skills_chat.agents[ChatAgent.objects.get().chat_id]["skills"] == ["skill-mi-truco"]
    assert ask(client, queve, world.student, P, f"chat/{P}+skill:su-truco").status_code == 400
    assert not agents_api.asked[1:]                                       # LibreChat was not asked


def test_librechat_refuses_the_key_once_and_another_one_is_made(client, queve, world, fake_skills_chat, agents_api):
    assert ask(client, queve, world.student, P, f"chat/{P}").status_code == 200
    first = AgentsKey.objects.get().key
    agents_api.refuse_once = 401
    assert ask(client, queve, world.student, P, f"chat/{P}").status_code == 200
    kept = AgentsKey.objects.get()
    assert kept.key != first and agents_api.asked[-1][0] == kept.key
    assert list(fake_skills_chat.api_keys) == [kept.key_id]          # the old one, deleted
    agents_api.status = 500
    failed = ask(client, queve, world.student, P, f"chat/{P}")
    assert failed.status_code == 502 and failed.json()["error"]["message"] == "Falló el modelo"
    fake_skills_chat.down = True
    assert ask(client, queve, world.mate, P, f"chat/{P}").json()["error"]["code"] == "unavailable"


def stored_agents_key(kept: AgentsKey) -> str:
    """What the database holds in the column of the key, without the model."""
    from django.db import connections

    connection = connections[AgentsKey.objects.db]
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT key FROM {AgentsKey._meta.db_table} WHERE id = %s", [kept.pk])
        return cursor.fetchone()[0]


def test_the_key_of_the_agents_api_is_kept_encrypted(client, queve, world, fake_skills_chat, agents_api):
    """E3: a copy of the database of the chat alone does not give the keys of LibreChat of the identities: the chat
    keeps them (models.AgentsKey) encrypted with the key of the data of the person in the project."""
    assert ask(client, queve, world.student, P, f"chat/{P}").status_code == 200
    kept = AgentsKey.objects.get(subject=identity(queve, world.student))
    assert (kept.project_id, kept.person) == (P, world.student)
    given = fake_skills_chat.api_keys[kept.key_id]["key"]
    stored = stored_agents_key(kept)
    assert stored and given not in stored
    # It is read back, and it is the one used.
    assert kept.key == given and agents_api.asked[-1][0] == given
    assert ask(client, queve, world.student, P, f"chat/{P}").status_code == 200
    assert agents_api.asked[-1][0] == given and list(fake_skills_chat.api_keys) == [kept.key_id]


def test_a_key_that_cannot_be_read_is_made_again(client, queve, world, fake_skills_chat, agents_api):
    """A key whose encryption cannot be read (the key of the data of the person, erased): the chat makes another key in
    LibreChat and deletes the old one."""
    from django.db import connections

    assert ask(client, queve, world.student, P, f"chat/{P}").status_code == 200
    first = AgentsKey.objects.get()
    with connections[AgentsKey.objects.db].cursor() as cursor:
        cursor.execute(f"UPDATE {AgentsKey._meta.db_table} SET key = %s WHERE id = %s", ["qvk1:unreadable", first.pk])
    assert AgentsKey.objects.get().key == ""
    assert ask(client, queve, world.student, P, f"chat/{P}").status_code == 200
    kept = AgentsKey.objects.get()
    assert kept.key and kept.key != first.key and agents_api.asked[-1][0] == kept.key
    assert list(fake_skills_chat.api_keys) == [kept.key_id] and first.key_id not in fake_skills_chat.api_keys


# -- The life of the agents ------------------------------------------------------------------------------

def test_the_agents_follow_the_project(client, queve, world, plugins, fake_skills_chat, agents_api):
    ask(client, queve, world.student, P, f"chat/{P}+skill:corregir")
    ask(client, queve, world.student, P, f"chat/{P}+mcp:{world.lab['slug']}")
    ask(client, queve, world.student, P, f"chat/{P}+model:llm-reasoning")
    with_skill, with_lab, large = ChatAgent.objects.order_by("pk")
    # The skill changes: the same agent (its copy is the same skill). It is deleted: so is its agent.
    plugins.change_skill(P, "corregir", description="Otra.")
    assert queve.emit("skill.changed", P, {"skill": f"p:{world.skill['pk']}"})[0] == 200
    assert librechat.sync_project(P) and ChatAgent.objects.count() == 3
    plugins.remove_skill(P, "corregir")
    assert queve.emit("skill.deleted", P, {"skill": f"p:{world.skill['pk']}"})[0] == 200
    assert librechat.sync_project(P)
    assert not ChatAgent.objects.filter(pk=with_skill.pk).exists() and with_skill.chat_id not in fake_skills_chat.agents
    # The model is no longer offered, the server goes: their agents go.
    queve.open_project(P, "Programación", services=EVERYTHING, api=["chat"], models=["llm-chat"])
    plugins.remove_server(P, world.lab["slug"])
    assert queve.emit("mcp-server.deleted", P, {"server": str(world.lab["pk"])})[0] == 200
    assert librechat.sync_project(P)
    assert not ChatAgent.objects.exists() and not fake_skills_chat.agents


def test_unused_agents_go_and_so_do_those_of_a_deleted_project(client, queve, world, fake_skills_chat, agents_api):
    ask(client, queve, world.student, P, f"chat/{P}")
    ask(client, queve, world.student, P, f"chat/{P}+model:llm-reasoning")
    old, recent = ChatAgent.objects.order_by("pk")
    ChatAgent.objects.filter(pk=old.pk).update(used_at=timezone.now() - timedelta(days=conf.agents_idle_days() + 1))
    assert agents.cleanup() == {"deleted": 1, "failed": 0}
    assert list(fake_skills_chat.agents) == [recent.chat_id]
    # The project is deleted: queve asks each service for its data, and the chat confirms.
    queve.open_project(P, "Programación", status="deleting", services=EVERYTHING, api=["chat"])
    assert queve.emit("project.deleting", P, {"slug": P})[0] == 200
    assert not ChatAgent.objects.exists() and not fake_skills_chat.agents
    assert [d["project"] for d in queve.deletions] == [P]


def test_the_group_has_its_members_with_only_the_chat_by_api(world, queve):
    queve.open_project(P, "Programación", services=["chat"], api=["chat"])
    assert librechat.customises_chat(P)
    queve.open_project(P, "Programación", services=["chat"], api=[])
    assert not librechat.customises_chat(P)
