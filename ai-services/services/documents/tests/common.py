"""What the tests of the documents share alone and installed in queve (conftest.py takes it in both): a fake gateway
(embeddings, reranker and answers, deterministic), the settings of the documents in the tests, the files to upload
and the addresses of an expert. The world of each pass (its projects, people, browser and queue) is in alone.py, on
the double of queve, and in in_queve.py, on the real Governance and Distribution."""

from __future__ import annotations

import hashlib
import io
import json
import math
import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

DIMS = 8


def fake_vector(text: str) -> list[float]:
    """A bag of words hashed in 8 dimensions: texts with the same words are close."""
    v = [0.0] * DIMS
    for w in re.findall(r"\w+", text.lower()):
        if len(w) > 2:
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIMS] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class FakeGateway:
    def __init__(self):
        self.reranker = True
        self.answer = "Hay dos convocatorias [1]."
        self.calls = []
        self.asked = []             # the fields of each stream beyond its messages (without reasoning…)
        self.fail_with = None

    def embed(self, texts, query=True):
        self.calls.append(("embed", texts))
        return [fake_vector(t) for t in texts]

    def rerank(self, query, documents):
        self.calls.append(("rerank", query))
        if not self.reranker:
            return None
        words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 3}
        return [len(words & set(re.findall(r"\w+", d.lower()))) / (len(words) or 1) for d in documents]

    def stream(self, payer, model, messages, max_tokens, **params):
        self.calls.append(("stream", payer, model, messages))
        self.asked.append(params)
        if self.fail_with:
            raise self.fail_with
        for word in self.answer.split(" "):
            yield {"delta": word + " "}
        yield {"usage": {"prompt_tokens": 100, "completion_tokens": 10}}

    def complete(self, payer, model, messages, max_tokens=300):
        self.calls.append(("complete", payer, model, messages))
        return "consulta reescrita", {}


@pytest.fixture(autouse=True)
def documents_settings(settings, tmp_path):
    settings.INFERENCE_URL = "http://gateway.invalid"
    settings.CHAT_GATEWAY_KEY = "sk-chat"
    settings.DOCUMENTS_RERANK_THRESHOLD = 0.3
    # The tests of the pages, the API and the access answer with the double of the answer in one step (FakeGateway.
    # stream); those of the agent turn it on (test_agent.py, agent_on), as the default of the service is.
    settings.DOCUMENTS_ANSWER_STRATEGY = "rag"
    from django.core.cache import cache
    cache.clear()
    yield settings
    cache.clear()


@pytest.fixture
def gateway(monkeypatch):
    fake = FakeGateway()
    monkeypatch.setattr("documents.llm.embed", fake.embed)
    monkeypatch.setattr("documents.llm.rerank", fake.rerank)
    monkeypatch.setattr("documents.llm.stream", fake.stream)
    monkeypatch.setattr("documents.llm.complete", fake.complete)
    return fake


@pytest.fixture
def collection(world):
    from documents.models import Collection

    # An assistant of the project: all its members use it.
    c = Collection.objects.create(project=world.project, name="Redes de ordenadores",
                                  contact="el profesor", created_by=world.lead.username, scope="project")
    return c


def upload(name: str, content: bytes | str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content.encode() if isinstance(content, str) else content)


def zip_upload(name: str, files: dict[str, bytes | str]) -> SimpleUploadedFile:
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for path, data in files.items():
            z.writestr(path, data)
    return SimpleUploadedFile(name, buffer.getvalue())


FAKE_DOCLING = "# Guía convertida\n\nIntro.<!-- page-break -->## Sección dos\n\nTexto de la página dos."


def at(rest: str = "", name: str = "Redes de ordenadores") -> str:
    """The address of a page of an assistant of the tests (by default, that of the fixture
    `collection`), under its project: /p/<project>/experts/<id>/<rest>."""
    from documents.models import Collection

    return Collection.objects.get(name=name).get_absolute_url() + rest


def cid(name: str = "Redes de ordenadores") -> str:
    """The identifier of an assistant of the tests, by its name."""
    from documents.models import Collection

    return Collection.objects.get(name=name).slug


def api(rest: str = "", name: str = "Redes de ordenadores") -> str:
    """The route of an expert of the tests in the public API (docs/design/documents.md, 11), as `at` is its
    page: /api/queve/v1/experts/<id>/<rest>."""
    return f"/api/queve/v1/experts/{cid(name)}" + (f"/{rest}" if rest else "")


def own_page(response) -> dict:
    """What an own page carries for its component (documents/pages.py; queve_service/pages.py, render): its element,
    its project and its attributes."""
    import html
    import re

    found = re.search(rb'<div id="queve-own-page" ([^>]*)>', response.content)
    assert found, response.content[:500]
    data = {k: html.unescape(v) for k, v in re.findall(r'data-([a-z-]+)="([^"]*)"', found.group(1).decode())}
    return {**data, "attributes": json.loads(data["attributes"])}


def experts_api(project) -> str:
    """The route of the experts of a project in the API: the list, and creating one."""
    return f"/api/queve/v1/projects/{project.address}/experts"


def boot_answer(client, url: str):
    """The answer of the API to the bootstrap of the own page `url` (see boot): its status says who may open it."""
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code)
    page = own_page(r)
    attributes, project = page["attributes"], page["project"]
    if attributes.get("collection"):
        address = f"/api/queve/v1/collections/{attributes['collection']}/app" + ("?embed=1" if attributes.get("embed") else "")
    elif page["element"] == "queve-my-documents":
        address = f"/api/queve/v1/projects/{project}/app?page=my_documents"
    else:
        address = f"/api/queve/v1/projects/{project}/app?page={attributes.get('page', '')}"
    return client.get(address)


def boot(client, url: str) -> dict:
    """The bootstrap of the app at the own page `url`, as its component asks it to the API with the token of context of
    the person (GET collections/{c}/app, or projects/{p}/app for a new expert and «Mis documentos»)."""
    answer = boot_answer(client, url)
    assert answer.status_code == 200, (url, answer.status_code, answer.content[:300])
    return answer.json()


class Conformance:
    """Each response of the tests against the schema of its route, method and code in the OpenAPI of queve
    (config/api/queve-v1.yaml, with the part of the documents, openapi.yaml of their folder), alone and installed
    (portal/tests/openapi.py, which this follows). Without the working tree (the tests in a container), nothing."""

    PREFIX = "/api/queve/v1"

    def __init__(self):
        from pathlib import Path

        found = next((p / "config/api/queve-v1.yaml" for p in Path(__file__).resolve().parents
                      if (p / "config/api/queve-v1.yaml").exists()), None)
        self.spec = None
        if found is not None:
            import yaml

            self.spec = yaml.safe_load(found.read_text())
            own = yaml.safe_load((Path(__file__).resolve().parents[1] / "openapi.yaml").read_text())
            self.spec["paths"].update(own["paths"])
            for kind, items in own["components"].items():
                self.spec["components"][kind].update(items)

    def route(self, path: str) -> str:
        path = path.split("?")[0].removeprefix(self.PREFIX)
        for name in self.spec["paths"]:
            if re.match("^" + re.sub(r"\\\{[a-z_]+\\\}", "[^/]+", re.escape(name)) + "$", path):
                return name
        raise AssertionError(f"{path} is not in the OpenAPI")

    def check(self, method: str, path: str, response) -> None:
        if self.spec is None:
            return
        from jsonschema import Draft202012Validator

        name = self.route(path)
        operation = self.spec["paths"][name].get(method.lower())
        if operation is None:
            assert response.status_code == 405, f"{method} {name} is not in the OpenAPI"
            return
        status = str(response.status_code)
        assert status in operation["responses"], f"{method} {name}: {status} not documented"
        documented = operation["responses"][status]
        if "$ref" in documented:
            documented = self.spec["components"]["responses"][documented["$ref"].rsplit("/", 1)[1]]
        if "content" not in documented:
            assert not response.content, f"{method} {name}: {status} has a body"
            return
        content_type = response["Content-Type"].split(";")[0]
        assert content_type in documented["content"], f"{method} {name}: {content_type} not documented"
        if content_type == "application/json":
            schema = documented["content"]["application/json"]["schema"]
            Draft202012Validator({**schema, "components": self.spec["components"]}).validate(response.json())
