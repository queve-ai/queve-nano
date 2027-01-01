"""The experts with «Acceso por API» as models of /api/openai/v1 (documents/served.py; docs/design/documents.md, 12):
which experts are models and of whose keys, the decision of the door with where it sends them (straight to the route
of the [[served_models]] of the documents, with a token of context of who asks: docs/design/custom-services.md, 1.2),
who may call that route, and the answer in the format of OpenAI, whole and by parts."""

import json
from urllib.parse import urlsplit

import pytest
from django.utils import timezone

from documents import served
from documents.models import Collection
from projects import catalog, keys, usage
from projects.models import ApiKey, Membership
from tests.conftest import join

from .conftest import publish_markdown
from .conftest import features_on

pytestmark = pytest.mark.django_db
TEXT = "# Normativa\n\n## Convocatorias\n\nHay dos convocatorias por curso para defender el trabajo.\n"


@pytest.fixture(autouse=True)
def on(settings):
    features_on(settings)


@pytest.fixture
def expert(world, collection, gateway):
    publish_markdown(world.lead, collection, "Normativa", TEXT)
    Collection.objects.filter(pk=collection.pk).update(api_access=True, terms_accepted_at=timezone.now())
    collection.refresh_from_db()
    return collection


def ask(client, m, body, token=None):
    """As the door: to the route where the decision says that its service answers that model, with the token of
    context of who asks for that service (projects/catalog.py, served_target)."""
    target = catalog.served_target(m, body["model"])
    assert target is not None, body["model"]
    return client.post(urlsplit(target["url"]).path + "/chat/completions", json.dumps(body),
                       content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token or target['token']}")


def member(world, user):
    return Membership.objects.get(project=world.project, user=user)


# -- Which experts, and of whose keys -------------------------------------------------------------------

def experts_in(models: list[str]) -> list[str]:
    """The experts among the models that the portal serves (there is also the chat of the project, chat/…)."""
    return [m for m in models if m.startswith(served.PREFIX)]


def test_which_experts_are_models_and_of_whose_keys(world, expert, gateway):
    name = served.name_of(expert)
    assert experts_in(catalog.served_models(world.project)) == [name]
    assert served.models_of(world.other) == []
    # A personal one, only of its author.
    mine = Collection.objects.create(project=world.project, name="Mío", created_by=world.student.username, api_access=True)
    publish_markdown(world.student, mine, "Apuntes", TEXT)
    student, lead = member(world, world.student), member(world, world.lead)
    assert set(experts_in(catalog.served_models(world.project, student))) == {name, served.name_of(mine)}
    assert experts_in(catalog.served_models(world.project, lead)) == [name]
    assert served.name_of(mine) in keys.key_models(student) and served.name_of(mine) not in keys.key_models(lead)
    # Without «Acceso por API», without documents, or the project without the experts: none.
    Collection.objects.filter(pk=expert.pk).update(api_access=False)
    assert name not in catalog.served_models(world.project)
    Collection.objects.filter(pk=expert.pk).update(api_access=True)
    world.project.services_offered = ["chat"]
    world.project.save()
    assert experts_in(catalog.served_models(world.project)) == []


def test_the_gateway_allows_them_to_the_keys_of_their_persons(world, expert):
    student = member(world, world.student)
    ApiKey.objects.create(membership=student, token_hash="tok-ana", hint="sk-ana")
    name = served.name_of(expert)
    subject = usage.resolve("tok-ana", None, name)
    assert subject.deny == "" and subject.project == world.project.slug and subject.person == world.student.username
    assert usage.resolve("tok-ana", None, "expert-nope").deny_status == 404
    join(world.other, world.student)
    other = Membership.objects.get(project=world.other, user=world.student)
    ApiKey.objects.create(membership=other, token_hash="tok-other", hint="sk-oth")
    assert usage.resolve("tok-other", None, name).deny_status == 404


def test_the_door_sends_them_to_the_documents_and_the_gateway_does_not_have_them(world, expert, settings):
    """The decision says that a service serves it (served) and where: the route of the [[served_models]] of the
    documents where they run, with a token of context of who asks for the documents (served_by); the models of the
    key have it while it has «Acceso por API», and nothing is registered in the gateway (docs/design/documents.md,
    12; docs/design/custom-services.md, 1.2)."""
    from identity import context as contexts
    from projects import decisions

    student = member(world, world.student)
    keys.generate(None, student)
    token = ApiKey.objects.get(membership=student, revoked_at__isnull=True).token_hash
    name = served.name_of(expert)
    answer = decisions.answer(token, None, name)
    assert answer["allow"] and answer["served"] is True
    assert answer["served_by"]["url"] == settings.PORTAL_WEB_URL + "/internal/documents/v1/openai"
    claims = contexts.read(answer["served_by"]["token"])
    assert (claims["sub"], claims["prj"], claims["azp"]) == (world.student.username, world.project.slug, "documents")
    assert name in decisions.models(token)["models"]
    assert "served_by" not in decisions.answer(token, None, "llm-chat")
    # Off: at once, for the decision and for /v1/models.
    Collection.objects.filter(pk=expert.pk).update(api_access=False)
    assert name not in decisions.models(token)["models"] and not decisions.answer(token, None, name)["allow"]


def test_in_a_project_that_offers_only_the_experts_a_member_has_a_key_to_ask_them(client, world, expert,
                                                                                  monkeypatch):
    """E12: «Acceso por API» is the permission of the expert (docs/design/documents.md, 12.1): though its project
    offers nothing by API, its members can generate their key and ask it, and only it."""
    from django.urls import reverse

    from projects.models import Project

    Project.objects.filter(pk=world.project.pk).update(services_offered=[catalog.EXPERTS], api_offered=[],
                                                       api_models_offered=[])
    world.project.refresh_from_db()
    assert not catalog.offered_services(world.project, api=True)
    student = member(world, world.student)
    name = served.name_of(expert)
    keys.generate(None, student)
    token = ApiKey.objects.get(membership=student, revoked_at__isnull=True).token_hash
    assert keys.key_models(student) == [name]
    assert usage.resolve(token, None, name).deny == ""
    assert usage.resolve(token, None, "llm-chat").deny_status == 403
    answer = ask(client, student, {"model": name, "messages": [{"role": "user", "content": "¿Cuántas convocatorias hay?"}]})
    assert answer.status_code == 200, answer.content
    # Its tab «API» is there, and says so.
    client.force_login(world.student, backend="accounts.auth.KeycloakBackend")
    assert client.get(reverse("project_api", args=[world.project.slug])).status_code == 200
    rows = client.get(f"/api/queve/v1/projects/{world.project.slug}/api-access").json()["services"]
    assert [r["models"] for r in rows if r["id"] == "experts"] == [[name]]
    # Without «Acceso por API», there is nothing to use by API: no keys, and the one there is goes.
    Collection.objects.filter(pk=expert.pk).update(api_access=False)
    assert not keys.keys_allowed(student)
    assert keys.sync_keys(student)
    assert not ApiKey.objects.filter(membership=student, revoked_at__isnull=True).exists()
    with pytest.raises(keys.KeyError_, match="ningún modelo ni servicio por API"):
        keys.generate(None, student)


def test_a_change_of_the_expert_applies_it_when_it_is_saved(world, expert,
                                                           django_capture_on_commit_callbacks):
    from documents import changes
    from documents.forms import CollectionForm

    Collection.objects.filter(pk=expert.pk).update(api_access=False)
    expert.refresh_from_db()
    assert served.name_of(expert) not in served.models_of(world.project)
    form = CollectionForm(instance=expert)
    values = {f: form[f].value() for f in form.fields}
    with django_capture_on_commit_callbacks(execute=True):
        changes.save_settings(world.lead, CollectionForm({**values, "api_access": True, "chat_opens_at": "",
                                                          "chat_closes_at": ""}, instance=expert))
    assert served.models_of(world.project) == [served.name_of(expert)]       # at once: nothing to register


# -- Who calls ------------------------------------------------------------------------------------------

def test_only_with_a_token_of_context_of_an_active_member(client, world, expert):
    """The route gets who asks from the token of context that the decision gave the door, as any route of the
    service: without one, or with one that is not valid, nothing; once the person is no longer an active member, the
    decision gives no token, and the one that they had no longer finds the expert."""
    student = member(world, world.student)
    body = {"model": served.name_of(expert), "messages": [{"role": "user", "content": "¿Cuántas convocatorias hay?"}]}
    assert ask(client, student, body, token="wrong").status_code == 401
    assert client.post("/internal/documents/v1/openai/chat/completions", json.dumps(body),
                       content_type="application/json").status_code == 401
    token = catalog.served_target(student, body["model"])["token"]
    Membership.objects.filter(pk=student.pk).update(status=Membership.Status.SUSPENDED)
    assert catalog.served_target(student, body["model"]) is None
    assert client.post("/internal/documents/v1/openai/chat/completions", json.dumps(body),
                       content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 404


# -- The answer -----------------------------------------------------------------------------------------

def test_the_expert_answers_with_its_citations_as_links(client, world, expert, gateway, settings):
    student = member(world, world.student)
    body = {"model": served.name_of(expert), "messages": [
        {"role": "system", "content": "Eres un pirata."},             # the instructions are those of the expert
        {"role": "user", "content": [{"type": "text", "text": "¿Cuántas convocatorias hay?"}]}]}
    r = ask(client, student, body)
    assert r.status_code == 200, r.content
    data = r.json()
    content = data["choices"][0]["message"]["content"]
    assert data["object"] == "chat.completion" and data["model"] == served.name_of(expert)
    assert content.startswith("Hay dos convocatorias [1](") and settings.PUBLIC_URL in content
    assert data["queve"]["found"] and data["queve"]["sources"][0]["url"].startswith(settings.PUBLIC_URL)
    assert data["usage"] == {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}
    _, payer, _, messages = next(c for c in gateway.calls if c[0] == "stream")
    assert (payer.project, payer.subject) == (world.project.slug, world.student.username)       # their part of the quota, once
    assert "pirata" not in json.dumps(messages, ensure_ascii=False)
    from documents.models import QuestionLog

    assert QuestionLog.objects.get().channel == "api"


def test_the_citations_of_the_agent_are_links_although_its_sources_come_after_the_text(client, world, expert,
                                                                                         gateway, monkeypatch,
                                                                                         settings):
    """The agent sends its text and then its sources, once it has checked its citations: the citations stayed as
    [1], without their link, because the text was linked with the sources that had come before it (none)."""
    def agent_ask(identity, scope, question, history=None):
        yield {"type": "step", "id": 0, "tool": "search", "label": "Buscando", "status": "done", "summary": ""}
        yield {"type": "delta", "text": "Hay dos convocatorias [1"}
        yield {"type": "delta", "text": "]."}
        yield {"type": "sources", "sources": [{"n": 1, "url": "/e/x/docs/reglamento#art-2"}], "query": "",
               "reranked": True}
        yield {"type": "done", "found": True, "usage": {"input_tokens": 100, "output_tokens": 10}}

    monkeypatch.setattr("documents.service.ask", agent_ask)
    student = member(world, world.student)
    for stream in (False, True):
        r = ask(client, student, {"model": served.name_of(expert), "stream": stream,
                                  "messages": [{"role": "user", "content": "¿Cuántas convocatorias hay?"}]})
        if stream:
            chunks = [json.loads(line[5:]) for line in b"".join(r.streaming_content).decode().split("\n\n")
                      if line.startswith("data: {")]
            text = "".join(c["choices"][0]["delta"].get("content") or "" for c in chunks if c["choices"])
        else:
            text = r.json()["choices"][0]["message"]["content"]
        assert text == f"Hay dos convocatorias [1]({settings.PUBLIC_URL}/e/x/docs/reglamento#art-2).", (stream, text)


def test_the_answer_by_parts(client, world, expert, gateway):
    gateway.answer = "Hay dos convocatorias [1, 1]. Ver [2]."
    student = member(world, world.student)
    body = {"model": served.name_of(expert), "stream": True, "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": "¿Cuántas convocatorias hay?"}]}
    r = ask(client, student, body)
    assert r["Content-Type"].startswith("text/event-stream")
    lines = [line[5:].strip() for line in b"".join(r.streaming_content).decode().split("\n\n") if line.startswith("data:")]
    assert lines[-1] == "[DONE]"
    chunks = [json.loads(line) for line in lines[:-1]]
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in chunks if c["choices"])
    assert chunks[0]["choices"][0]["delta"]["role"] == "assistant"
    # [1, 1] became two links, though it arrived in two pieces; [2] has no source, so it stays as it was.
    assert text.count("[1](http") == 2 and "[1, 1]" not in text and "Ver [2]." in text
    finish = next(c for c in chunks if c["choices"] and c["choices"][0]["finish_reason"] == "stop")
    assert finish["queve"]["found"] and finish["queve"]["sources"]
    assert finish["provider_specific_fields"] == {"queve": finish["queve"]}       # what the gateway passes on
    assert chunks[-1]["choices"] == [] and chunks[-1]["usage"]["total_tokens"] == 110


def test_the_rules_of_the_expert(client, world, expert, gateway):
    student = member(world, world.student)
    question = {"model": served.name_of(expert), "messages": [{"role": "user", "content": "¿Cuántas convocatorias hay?"}]}
    Collection.objects.filter(pk=expert.pk).update(chat_closes_at=timezone.now())
    closed = ask(client, student, question)
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "chat_closed"
    Collection.objects.filter(pk=expert.pk).update(chat_closes_at=None, api_access=False)
    assert ask(client, student, question).json()["error"]["code"] == "model_not_found"
    Collection.objects.filter(pk=expert.pk).update(api_access=True)
    assert ask(client, student, {**question, "messages": []}).json()["error"]["code"] == "invalid_question"
    assert ask(client, student, {**question, "model": "expert-nope"}).status_code == 404
    # Another member's personal expert: not theirs.
    mine = Collection.objects.create(project=world.project, name="Mío", created_by=world.lead.username, api_access=True)
    publish_markdown(world.lead, mine, "Apuntes", TEXT)
    assert ask(client, student, {**question, "model": served.name_of(mine)}).status_code == 404


def test_the_analysis_counts_each_question_once(world, expert, ledger):
    """The request of the key to the expert (price zero) and that of the portal to the model, on behalf of the
    person: only the second counts."""
    from django.utils import timezone

    from stats import usage as stats_usage
    from stats.models import UsageDay

    ApiKey.objects.create(membership=member(world, world.student), token_hash="tok-ana", hint="sk-ana")
    ledger.add(0, key="tok-ana", model=served.name_of(expert), tokens_in=120, tokens_out=30)
    ledger.add("0.4", end_user=f"pu:{world.project.pk}:{world.student.pk}", tokens_in=100, tokens_out=10)
    stats_usage.usage_day(timezone.localdate())
    interactive = UsageDay.objects.filter(mode="interactive")       # not the embeddings of the publication
    assert [(u.model, u.requests) for u in interactive] == [("llm-chat", 1)]
