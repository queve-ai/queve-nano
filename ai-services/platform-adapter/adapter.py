"""The adapter: a platform for the AI services without queve, over any API compatible with that of OpenAI
(docs/design/platform-adapter.md). It answers the basic part of the contract of the services (config/api/
queve-internal-v1.yaml) and passes their requests to the models:

    POST /internal/v1/context          who calls (sources.py), their project, and a delegated token for the models
    GET  /internal/v1/default-models   the model of each use (ADAPTER_MODELS), and the optional parts that it has: none
    POST /internal/v1/data-keys        the keys of the data of the projects of the service (vault.py)
    POST /internal/v1/audit            a line of its own log
    GET  /api/queve/v1/projects, people…    the projects and the people that it has met (reads.py)
    GET  /api/openai/v1/models?for_service=true   what each model is, as queve-nano says it (catalogue.py); of a platform without
                                       that, their names
    *    /api/openai/v1/<path>         to ADAPTER_OPENAI_URL: only the paths of MODELS, with the delegated token
    GET  /health

It is a library: `Adapter.handle` answers a request of httpx, with nothing of a server. server.py serves it by HTTP, as a
service apart; and Local is the transport of a connection of the SDK in the process of the services (container/), where
nothing comes from outside to the internal API and so there is no credential between the two. The rest is the same in both.

What else a platform has is an Extension, which says its capabilities and answers its routes: the events, of the container.

With somebody who says who pays for a person who signed in (Payers), it also has the pages of the services (pages@1): a page
calls its service with a token of context (page_token), of one person in one project for one service.

What else a platform has is an Extension, which says its capabilities and answers its routes: the jobs and the files of the container
(container/services_container/jobs/).

What it does not have it says: 501 capability_absent (queve_service.capabilities) or 501 not_implemented, never an empty
answer. It counts no spend and applies no limit: those of the key of the models, wherever they are, are the only ones.

Its settings, all in its environment (load; env.example). No secret goes to its log nor to an error.
"""

from __future__ import annotations

import base64
import contextlib
import fnmatch
import hmac
import json
import logging
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx
from queve_common.texts import constants, texts_of
from queve_service.capabilities import absent, needed_by
from queve_service.errors import QueveError, Unavailable

import catalogue
import sources
from directory import ACTIVE, Directory
from reads import Reads
from vault import CONTEXT, LINK, TOKEN, Vault

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text


log = logging.getLogger("queve.adapter")

HEADERS = {"authorization", "origin", "x-forwarded-for"}
# What a person may do; and who owns the project, in the pages: manage what a service has of it. With a key, as in queve, nobody does.
SCOPES = ["projects:member", "projects:act"]
OWNER_SCOPES = [*SCOPES, "projects:read", "projects:write"]
KEYS_SECONDS = MODELS_SECONDS = 300
# What of the API of the models goes through, asked with the key of the platform: never its files, its batches nor its
# administration.
MODELS = {("GET", "models"), *(("POST", path) for path in (
    "chat/completions", "completions", "embeddings", "rerank", "audio/speech", "audio/transcriptions", "images/generations"))}
OPENAI = "/api/openai/v1/"
PEER = re.compile(r"/internal/[a-z][a-z0-9_]*/v1/api/")          # what a service asks to another one (queve_service.peers)
# How a model that reasons is asked not to, and for what: a material of a notebook has a limit of tokens, and with the reasoning in it, its
# JSON came cut. That of vLLM for Qwen, as in the catalog of compute of queve.
QUIET = {"disable": {"chat_template_kwargs": {"enable_thinking": False}}, "without": ["notebook-materials"]}
# Said when they are asked (adapter.SPENT), also by the jobs, in the language of who reads them.
__getattr__ = constants(t, {
    "BLIND": "This model does not see images. Choose another that sees them, or remove the image and send the message again.",
    "SPENT": ("The spending limit of this project, or yours in it, has run out: wait until it is renewed, or ask whoever runs the "
              "project for more."),
})
# The same, when it is known whose limit it is: {0}, when it is renewed.
OVER = {"person": later("Your spending limit in this project has run out.{0} If you need more before, ask an owner of the project."),
        "project": later("The project has no credits left, for any of its people.{0} If you need more before, its owners can ask for them."),
        "key": later("The spending limit of this key has run out.{0}")}
MONTHS = [later("January"), later("February"), later("March"), later("April"), later("May"), later("June"),
          later("July"), later("August"), later("September"), later("October"), later("November"), later("December")]
TIMEOUT = httpx.Timeout(600, connect=10)


def exhausted(limit: Mapping[str, Any] | None, of: str = "") -> str:
    """What a person reads when nothing is left: whose limit it is, and when it is renewed. `of`: whose, if who refuses has said it."""
    limit = limit or {}
    whose = of or limit.get("of") or ""
    if whose not in OVER:
        return __getattr__("SPENT")
    reset = ((limit.get("own") or {}) if whose == "person" else {}).get("limit_reset") or limit.get("limit_reset")
    try:
        day = datetime.fromisoformat(reset) if reset else None
    except ValueError:
        day = None
    return t(OVER[whose], t(" It is renewed on {0} {1}.", t(MONTHS[day.month - 1]), day.day) if day else "")


def over(text: str) -> str:
    """Whose the limit is that LiteLLM says that has run out: its text names it. "" if it does not."""
    return next((whose for name, whose in (("your limit in this project", "person"), ("credits of the project", "project"), ("limit of this key", "key"),
                                            ("End User=", "person"), ("EndUser=", "person"), ("Team=", "project"), ("Key=", "key")) if name in text), "")


# -- The settings --------------------------------------------------------------------------------------------------------------

class Misconfigured(RuntimeError):
    """A setting is missing or wrong: the adapter does not start."""


Offer = Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class Config:
    openai_url: str
    models: dict[str, str]
    services: dict[str, str] = field(repr=False)        # {service: the credential of its process, "" in this process}
    secret: str = field(repr=False)
    data: Path
    openai_key: str = field(default="", repr=False)
    service_token: str = field(default="", repr=False)  # with it, the platform knows that a service asks, and not the person with their key
    reasoning: tuple[str, ...] = ()                     # the models that reason, and can be asked not to
    # What each one offers in a project, if its manifest is known: {service: {the id of each [[service]]: that table}}. A service that
    # is apart offers itself, by its name.
    offers: Mapping[str, Offer] = field(default_factory=dict)

    def as_a_service(self) -> dict[str, str]:
        """What a request of a service says besides the key. Never one that a program orders by itself, which has the models of its key."""
        return {"x-nano-service": self.service_token} if self.service_token else {}


def _needed(environ: Mapping[str, str], name: str, least: int = 1) -> str:
    value = environ.get(name, "").strip()
    if len(value) < least:
        raise Misconfigured(f"{name}: {'missing' if not value else f'at least {least} characters'} (env.example)")
    return value


def _pairs(environ: Mapping[str, str], name: str, least: int = 1) -> dict[str, str]:
    """«a=1,b=2» as a dictionary; the error names the setting and never its value."""
    found = {}
    for item in filter(None, (i.strip() for i in _needed(environ, name).split(","))):
        key, _, value = item.partition("=")
        if not key.strip() or len(value.strip()) < least:
            raise Misconfigured(f"{name}: <name>=<value>,… with values of at least {least} characters")
        found[key.strip()] = value.strip()
    return found


def needed_uses(said: Mapping[str, Any]) -> list[str]:
    """The models that a [[service]] of a manifest cannot do without."""
    return [use for use in said.get("uses", ()) if of_a_model(use) and use not in said.get("optional_uses", ())]


# The models that the services take once for all the projects (container/services_container/settings.py): without one in this place they do
# without it, and a project that does not allow it cannot.
OF_THE_PLACE = ("embedding",)


def models_of(environ: Mapping[str, str]) -> dict[str, str]:
    """The model of each use: that of the chat also answers for the agents, unless another one is said."""
    found = _pairs(environ, "ADAPTER_MODELS")
    if "chat" not in found:
        raise Misconfigured("ADAPTER_MODELS: chat=<a model> at least")
    return {"agent": found["chat"], **found}


def load(environ: Mapping[str, str], here: Mapping[str, Offer] | None = None) -> Config:
    """The settings of the environment. `here`: the services of this process, with what they offer, instead of ADAPTER_SERVICES."""
    here = here or {}
    return Config(openai_url=_needed(environ, "ADAPTER_OPENAI_URL").rstrip("/"),
                    openai_key=environ.get("ADAPTER_OPENAI_KEY", "").strip(), service_token=environ.get("ADAPTER_SERVICE_TOKEN", "").strip(),
                    models=models_of(environ),
                    services=dict.fromkeys(here, "") or _pairs(environ, "ADAPTER_SERVICES", 16), secret=_needed(environ, "ADAPTER_SECRET", 32),
                    data=Path(environ.get("ADAPTER_DATA", "/data")), offers=here,
                    reasoning=tuple(filter(None, (name.strip() for name in environ.get("ADAPTER_REASONING", "").split(",")))))


def source_of(environ: Mapping[str, str], config: Config, client: httpx.Client) -> sources.Source:
    kind = environ.get("ADAPTER_SOURCE", "fixed")
    if kind == "nano":
        return sources.Nano(client, sources.own_api(config.openai_url))
    if kind != "fixed":
        raise Misconfigured("ADAPTER_SOURCE: fixed or nano")
    project = environ.get("ADAPTER_PROJECT", "0000000001")
    if not re.fullmatch(sources.ID_PATTERN, project):
        raise Misconfigured("ADAPTER_PROJECT: ten digits, as 0000000001")
    person = environ.get("ADAPTER_PERSON", "person")
    who = sources.Who(subject=person, name=environ.get("ADAPTER_PERSON_NAME", person),
                      email=environ.get("ADAPTER_PERSON_EMAIL", ""), project=project,
                      project_name=environ.get("ADAPTER_PROJECT_NAME", t("Project")), owner=True, confidential=environ.get("ADAPTER_CONFIDENTIAL", "") == "true")
    return sources.Fixed(who, _needed(environ, "ADAPTER_PERSON_KEY", 16))


# -- The answers -----------------------------------------------------------------------------------------------------------------

def answer(body: dict, seconds: int | None = None, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=body, headers={} if seconds is None else {"Cache-Control": f"private, max-age={seconds}"})


def invalid(message: str) -> QueveError:
    return QueveError(400, message, "invalid_request")


def bad_token(message: str) -> QueveError:
    return QueveError(401, message, "invalid_token", type="authentication_error", headers={"WWW-Authenticate": "Bearer"})


def error(e: QueveError) -> dict:
    """An error with the fields of those of queve."""
    return {"param": None, **e.error}


def _iso(moment: float) -> str:
    return datetime.fromtimestamp(moment, UTC).isoformat()


def bearer(header: str) -> str:
    kind, _, value = header.partition(" ")
    return value.strip() if kind.lower() == "bearer" else ""


def body_of(request: httpx.Request) -> dict:
    try:
        found = json.loads(request.read())
    except ValueError:
        raise invalid(t("The body is not JSON.")) from None
    if not isinstance(found, dict):
        raise invalid(t("The body is a JSON object."))
    return found


def serving(use: str, models: Mapping[str, str]) -> set[str]:
    """The models that serve a use of a manifest: that of `stt`, or any of `model:video-*`. What is not of a model (`jobs:…`) has none."""
    return {model for name, model in models.items() if fnmatch.fnmatchcase(name, use.removeprefix("model:"))}


def of_a_model(use: str) -> bool:
    return use != "models" and not use.startswith(("jobs:", "service:"))


def usable(who: sources.Who) -> sources.Who:
    if who.confidential:
        raise QueveError(403, t("The project is confidential, and this platform cannot guarantee where its data are processed."),
                         "confidential_project", type="permission_error")
    return who


class Passed(httpx.SyncByteStream):
    """The answer of a model as it comes. If what is behind is cut, whoever reads it knows: it never ends as if it were whole."""

    def __init__(self, found: httpx.Response):
        self._found = found

    def __iter__(self) -> Iterator[bytes]:
        try:
            yield from self._found.iter_bytes()
        except httpx.HTTPError as e:
            log.warning("the answer of a model was cut: %s", type(e).__name__)
            raise

    def close(self) -> None:
        self._found.close()


class Payers(Protocol):
    """Who pays for a person who signed in: a key of theirs for each project that they may use, wherever it comes from."""

    def who(self, subject: str, project: str) -> sources.Who:
        """The person in that project, with the key that pays, checked now; QueveError if they have none."""

    def renewed(self, subject: str, project: str, key: str) -> str:
        """Another key instead of one that the platform has refused with a 401; "" if there is none."""

    def for_consumers(self, who: sources.Who) -> frozenset[str] | None:
        """What the consumers of a project may use of the services, as its owners have chosen it; None: all."""


class Extension(Protocol):
    """An optional part of the contract."""

    @property
    def capabilities(self) -> Sequence[str]:
        """What the platform has with it."""

    def answer(self, request: httpx.Request, here: str) -> httpx.Response | None:
        """The answer to a request, or None if it is not one of its routes. `here`, as in Adapter.handle."""


class Adapter:
    def __init__(self, config: Config, source: sources.Source, client: httpx.Client, payers: Payers | None = None, origin: str = ""):
        """`payers`: with them there are pages, whose address is `origin`."""
        self.config, self.source, self.client, self.payers, self.origin = config, source, client, payers, origin
        self.vault, self.directory = Vault(config.data, config.secret), Directory(config.data)
        self.extensions: list[Extension] = [Reads(self)]
        # The paths of the models that an extension does as jobs when a page asks them; and whether that is the only way that there is.
        self.as_jobs: frozenset[str] = frozenset()
        self.only_as_jobs = False
        # Who wants to know that something of a project, or of a person in it, is not as it was: (subject, project, whether they are
        # back in it after leaving it).
        self.on_change: list[Callable[[str, str, bool], None]] = []
        self.routes: dict[tuple[str, str], Callable[[httpx.Request, str], httpx.Response]] = {
            ("POST", "/internal/v1/context"): self.context, ("GET", "/internal/v1/default-models"): self.default_models,
            ("POST", "/internal/v1/data-keys"): self.data_keys, ("POST", "/internal/v1/audit"): self.audit}

    def close(self) -> None:
        self.client.close()
        self.directory.close()
        self.vault.close()

    def handle(self, request: httpx.Request, here: str = "") -> httpx.Response:
        """The answer of the platform to a request. `here`: the service of this process that asks, which needs no credential;
        only Local gives it, never what a request says."""
        try:
            path = request.url.path
            if route := self.routes.get((request.method, path)):
                return route(request, here or self.service(request))
            if path.startswith(OPENAI) and (request.method, path.removeprefix(OPENAI)) in MODELS and not self.not_now(request, path):
                return self.openai(request, path.removeprefix(OPENAI))
            for extension in self.extensions:
                if (found := extension.answer(request, here)) is not None:
                    return found
            return self.lacking(request)
        except QueveError as e:
            return httpx.Response(e.status, json={"error": error(e)}, headers=e.headers)
        except httpx.HTTPError as e:
            log.warning("what is behind does not answer: %s", type(e).__name__)      # its text may carry an address
            return httpx.Response(503, json={"error": error(Unavailable())})

    def not_now(self, request: httpx.Request, path: str) -> bool:
        """Whether a request to a model is not answered at once: what the platform only does as a job, and what a page or a program asks from
        outside, which an extension does so too."""
        if path.removeprefix(OPENAI) not in self.as_jobs:
            return False
        return self.only_as_jobs or not bearer(request.headers.get("Authorization", "")).startswith(TOKEN)

    def lacking(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/health":
            return httpx.Response(200, text="ok")
        if path.removeprefix(OPENAI) in self.as_jobs:
            raise QueveError(501, t("This platform does not answer that at once: it is ordered as a job."), "only_deferred")
        if needed := needed_by(path):
            raise absent(needed)
        if path.startswith(("/internal/", "/api/")):
            raise QueveError(501, t("This platform does not answer {0} {1} yet.", request.method, path), "not_implemented")
        raise QueveError(404, t("It does not exist."), "not_found")

    # -- The internal API ----------------------------------------------------------------------------------------------------

    def service(self, request: httpx.Request) -> str:
        """The service of the process that calls, by its credential."""
        name, given = request.headers.get("X-Queve-Service", ""), request.headers.get("X-Queve-Service-Token", "")
        known = self.config.services.get(name)
        if not known or not hmac.compare_digest(given.encode(), known.encode()):
            raise QueveError(403, t("The credential of the process is missing, or it is not the one of that service."), "forbidden", type="permission_error")
        return name

    def context(self, request: httpx.Request, service: str) -> httpx.Response:
        body = body_of(request)
        original = body.get("request")
        if not isinstance(original, dict) or not isinstance(original.get("path"), str) or not isinstance(original.get("method"), str):
            raise invalid("«request»: {method, path, query, headers}.")
        headers = original.get("headers") or {}
        if not isinstance(headers, dict) or set(headers) - HEADERS or not all(isinstance(v, str) for v in headers.values()):
            raise invalid(t("«request.headers»: only {0}, in lower case (never the session of the web).", ', '.join(sorted(HEADERS))))
        try:
            found = self.resolve(service, body, headers)
        except QueveError as e:
            if isinstance(e, Unavailable):
                raise
            found = {"refusal": {"status": e.status, "error": error(e), **({"headers": e.headers} if e.headers else {})}}
        # Asked every time, as queve does with a key: a revoked one stops counting at once.
        return answer(found, 0)

    def refusals(self, service: str, who: sources.Who) -> dict[str, str]:
        """Why each thing that a service offers cannot be used in a project: it does not allow the model of one of its uses. Said
        before asking it. Where the person may choose the model (`model_needs`), any other that the project allows may do: the
        service offers those that fit. What it can do without (`optional_uses`) does not count, unless it is OF_THE_PLACE."""
        found = {name: t("In the project «{0}» only its owners and its editors use this. Ask one of them to let you.", who.project_name)
                 for name in self.config.offers.get(service, {}) if self.withheld(name, who)}
        if who.models is None:
            return found
        for offered, said in self.config.offers.get(service, {}).items():
            choices = said.get("model_needs", ()) if who.models else ()
            asked = [use for use in said.get("uses", ()) if use not in choices and (use in OF_THE_PLACE or use not in said.get("optional_uses", ()))]
            lacking = sorted({model for use in asked if (serve := serving(use, self.config.models)) and not serve & who.models for model in serve})
            if lacking and offered not in found:
                found[offered] = (t("The project «{0}» does not allow the use of {1}, and this service needs it.",
                                    who.project_name, ', '.join(f'«{m}»' for m in lacking)))
        return found

    @staticmethod
    def withheld(offered: str, who: sources.Who) -> bool:
        """Whether the owners of the project have not let its consumers use something, and the person is one of them."""
        return who.offered is not None and offered not in who.offered

    def with_a_key(self, service: str, who: sources.Who) -> sources.Who:
        """The person of a key. It says that they are a consumer, and not what those may use, which may change while the key lasts."""
        if who.consumer and who.offered is None and self.payers is not None:
            who = replace(who, offered=self.payers.for_consumers(who))
        return who if who.offered is None else self.usable_in(service, who)

    def lacks_model(self, service: str, who: sources.Who) -> QueveError | None:
        """The refusal of a service of which nothing can be used in a project."""
        refusals = self.refusals(service, who)
        if not refusals or len(refusals) < len(self.config.offers[service]):
            return None
        return QueveError(403, next(iter(refusals.values())), "model_not_allowed", type="permission_error")

    def usable_in(self, service: str, who: sources.Who) -> sources.Who:
        if lacking := self.lacks_model(service, usable(who)):
            raise lacking
        return who

    def asked_by_another(self, service: str, who: sources.Who) -> sources.Who:
        """The person for whom another service asks. What they may use was looked at in that one: a shared notebook is read aloud also
        where its consumers do not have the speech."""
        return self.usable_in(service, replace(who, offered=None))

    def page_token(self, subject: str, project: str, service: str) -> tuple[str, float]:
        """The token of context with which the page of a service calls it, on behalf of a person who signed in, and when it
        ends."""
        if self.payers is None or service not in self.config.services:
            raise QueveError(404, t("That service does not exist."), "not_found")
        who = self.usable_in(service, self.payers.who(subject, project))
        return self.vault.token({"service": service, "project": who.project, "subject": who.subject}, CONTEXT)

    def of_a_page(self, service: str, token: str, origin: str) -> sources.Who:
        """The person of a token of context. It carries no key: that of the person in the project is looked for, and checked,
        in each request."""
        claims = self.vault.claims(token, CONTEXT)
        if self.payers is None or claims is None or claims["service"] != service or (origin and origin != self.origin):
            raise bad_token(t("That context token is not valid here, or has expired."))
        return self.payers.who(claims["subject"], claims["project"])

    def link(self, claims: dict, path: str, until: float) -> str:
        """An address of the API that opens by itself for a person in a project, as `service` asked it (the claims), who gets no other
        with it. The same one until it ends: a page that asks again does not load it again."""
        sealed = self.vault.link({**{k: claims[k] for k in ("service", "project", "subject")}, "path": path.partition("?")[0]}, until)
        return f"{path}{'&' if '?' in path else '?'}access={sealed}"

    def of_a_link(self, access: str, path: str) -> tuple[str, sources.Who]:
        """The service and the person of a signed link, looked for now: who leaves the project no longer opens it."""
        claims = self.vault.claims(access, LINK)
        if self.payers is None or claims is None or claims["path"] != path:
            raise bad_token(t("That link is not valid, or has expired."))
        return claims["service"], self.payers.who(claims["subject"], claims["project"])

    def caller(self, service: str, body: dict, headers: dict) -> tuple[str, sources.Who | None]:
        """How they call and who they are (None, without a credential), or the refusal of who may not do what the route asks
        (`scope`)."""
        credential = bearer(headers.get("authorization", ""))
        via, who = "anonymous", None
        if credential.startswith(CONTEXT):
            via, who = "context", self.usable_in(service, self.of_a_page(service, credential, headers.get("origin", "")))
        elif isinstance(body.get("access"), str) and not credential:
            of, person = self.of_a_link(body["access"], body["request"]["path"])
            if of != service:
                raise bad_token(t("That link is not valid, or has expired."))
            via, who = "link", self.usable_in(service, person)
        elif self.payers and PEER.match(body.get("request", {}).get("path", "")) and (claims := self.vault.claims(credential, TOKEN)):
            # What another service of this process asks for the person that it answers; never at an address that is published.
            via, who = "context", self.asked_by_another(service, self.payers.who(claims["subject"], claims["project"]))
        elif body.get("access") is not None or (headers.get("authorization") and not (credential and body.get("keys"))):
            raise bad_token(t("That token is not valid: this platform only takes the key of a person."))
        elif credential:
            via, who = "key", self.with_a_key(service, usable(self.source.who(credential)))
        self._allowed(body.get("scope"), via, who)
        return via, who

    def _allowed(self, scope: str | None, via: str, who: sources.Who | None) -> None:
        if scope and who is None:
            raise QueveError(401, t("The key is missing."), "missing_token", type="authentication_error")
        if scope and scope not in self.scopes(via, who):
            raise QueveError(403, t("Only an owner of the project can do that, from its page.") if scope in OWNER_SCOPES
                             else t("With this key you do not have the permission «{0}».", scope), "not_allowed", type="permission_error")

    @staticmethod
    def scopes(via: str, who: sources.Who | None) -> list[str]:
        return [] if who is None else OWNER_SCOPES if via == "context" and who.owner else SCOPES

    def resolve(self, service: str, body: dict, headers: dict) -> dict:
        via, who = self.caller(service, body, headers)
        found: dict = {"via": via, "person": None, "project": None, "role": None, "seen_as": None,
                       "permissions": {"view": False, "manage": False, "create": []}, "scopes": self.scopes(via, who),
                       "audit": {"via": via}, "models": self.models_in(who)}
        if who is not None:
            found["person"] = {"subject": who.subject, "name": who.name, "email": who.email, "is_staff": False, "is_active": True}
        ref = body.get("project")
        if ref and (who is None or ref not in (who.project, who.address)):
            found["project_refusal"] = {"status": 404, "error": error(QueveError(404, t("That project does not exist."), "not_found"))}
        elif who is not None:
            self.note(service, who)
            found.update(project=self.project(who), role="owner" if who.owner else "member", permissions=self.permissions(who.owner))
            if body.get("delegate"):
                token, until = self.vault.token({"service": service, "project": who.project, "subject": who.subject, "key": who.key,
                                                 "page": via in ("context", "link")})
                found["token"] = {"value": token, "expires_at": _iso(until)}
        return found

    def models_in(self, who: sources.Who | None) -> dict[str, str]:
        """The model of each use, without those that the project does not allow: a service that can do without one offers less. That of the
        chat always goes: what is asked with it is refused with the reason."""
        allowed = who.models if who is not None else None
        return {use: model for use, model in self.config.models.items() if allowed is None or model in allowed or use == "chat"}

    def note(self, service: str, who: sources.Who) -> None:
        """A person comes to a service in a project. Nobody is in one whose data are being deleted."""
        new, back = self.directory.saw(who)
        if self.directory.state(who.project) != ACTIVE:
            raise QueveError(404, t("That project has been deleted."), "not_found")
        # The services that this one asks (peers@1) are in the project too: they have to know it to answer.
        asked = {use.removeprefix("service:") for offered in self.config.offers.get(service, {}).values() for use in offered.get("uses", ())
                 if use.startswith("service:")}
        if any([self.vault.saw(name, who.project) for name in (service, *sorted(asked & set(self.config.services)))]) or new:
            for tell in self.on_change:
                tell(who.subject, who.project, back)

    @staticmethod
    def permissions(owner: bool) -> dict:
        return {"view": True, "manage": owner, "create": []}

    def project(self, who: sources.Who) -> dict:
        """A project as a service sees it: what it offers is what it can use of every service, by the names of their manifests."""
        refusals = {name: why for app in self.config.services for name, why in self.refusals(app, who).items()}
        services = sorted({name for app in self.config.services for name in self.config.offers.get(app, (app,))} - set(refusals))
        return {"id": who.project, "url": f"/p/{who.address or who.project}/", "address": who.address,
                "name": who.project_name or who.project, "status": "active", "personal": who.personal,
                "in_force": True, "is_deleting": False, "ends_on": None, "storage_mb": None,
                "effective": {"services": services if self.payers else [], "api": services, "members_create": [],
                              "chat_models": [self.config.models["chat"]], "refusals": refusals, "creation_refusals": {}}}

    def capabilities(self) -> list[str]:
        """The optional parts of the contract that this one has."""
        return sorted({*(["pages@1"] if self.payers else []), *(name for e in self.extensions for name in e.capabilities)})

    def default_models(self, request: httpx.Request, service: str) -> httpx.Response:
        return answer({"models": self.config.models, "reasoning": dict.fromkeys(self.config.reasoning, QUIET), "capabilities": self.capabilities()}, MODELS_SECONDS)

    def owners_of(self, body: dict) -> tuple[set[tuple[str, str]], list[str]]:
        """The owners whose keys a request wants, by themselves or by the number of their key, and the keys that are gone."""
        owners, ids = body.get("owners") or [], body.get("ids") or []
        if not isinstance(owners, list) or not isinstance(ids, list) or len(owners) + len(ids) > 1000:
            raise invalid(t("«owners» and «ids»: lists, up to 1000 in all."))
        wanted, gone = set(), []
        for owner in owners:
            if not isinstance(owner, dict) or not isinstance(owner.get("project"), str) or not isinstance(owner.get("subject", ""), str):
                raise invalid(t("Each owner is {project, subject} (subject, \"\" for the key of the project)."))
            wanted.add((owner["project"], owner.get("subject", "")))
        for key_id in map(str, ids):
            known = self.vault.owner_of(int(key_id)) if re.fullmatch("[0-9]{1,18}", key_id) else None
            if known is None:
                gone.append(key_id)
            else:
                wanted.add(known)
        return wanted, gone

    def data_keys(self, request: httpx.Request, service: str) -> httpx.Response:
        wanted, gone = self.owners_of(body_of(request))
        until, keys = _iso(datetime.now(UTC).timestamp() + KEYS_SECONDS), []
        # Only of the projects in which this service has been: the others, neither given nor gone.
        for project, subject in sorted(w for w in wanted if self.vault.has_seen(service, w[0])):
            key_id, key = self.vault.key_of(project, subject)
            keys.append({"id": str(key_id), "owner": {"project": project, "subject": subject},
                         "key": base64.b64encode(key).decode(), "expires_at": until})
        return answer({"keys": keys, "gone": gone}, KEYS_SECONDS)

    def audit(self, request: httpx.Request, service: str) -> httpx.Response:
        body = body_of(request)
        if not all(isinstance(body.get(name), str) and body[name] for name in ("action", "target")):
            raise invalid(t("«action» and «target»: strings that are not empty."))
        kept = ("subject", "action", "target", "project", "details", "context")
        self.vault.audit({"at": datetime.now(UTC).isoformat(), "service": service, **{k: body[k] for k in kept if k in body}})
        return httpx.Response(204)

    # -- The models ------------------------------------------------------------------------------------------------------------

    def openai(self, request: httpx.Request, path: str) -> httpx.Response:
        claims = self.vault.claims(bearer(request.headers.get("Authorization", "")))
        if claims is None:
            raise bad_token(t("The token is missing, or it is not valid here."))
        if path == "models" and request.url.params.get("for_service") == "true":
            if (said := self.catalogue(request, claims)) is not None:
                return said
        found, key = self.paid(request, f"{self.config.openai_url}/{path}", claims)
        if found.status_code >= 300:
            with contextlib.closing(found):
                return self.refusal(found, key, own=not claims["key"])
        return httpx.Response(found.status_code, headers={"Content-Type": found.headers.get("Content-Type", "application/json")},
                              stream=Passed(found))

    def catalogue(self, request: httpx.Request, claims: dict) -> httpx.Response | None:
        """What each model of the key is, as queve-nano says it. A model that its catalogue does not have, no machine of the project
        serves, though /v1/models names it. None: the platform does not say it (an older queve-nano, or another API)."""
        found, key = self.paid(request, f"{sources.own_api(self.config.openai_url)}/models", claims)
        with contextlib.closing(found):
            if found.status_code in (401, 403, 429) or found.status_code >= 500:
                return self.refusal(found, key, own=not claims["key"])
            if found.status_code != 200:
                return None
            try:
                said = catalogue.entries(json.loads(found.read()))
            except ValueError:
                return None
        return None if said is None else answer({"object": "list", "data": said})

    def paid(self, request: httpx.Request, url: str, claims: dict) -> tuple[httpx.Response, str]:
        """The answer of the platform to a request, and the key that it was asked with."""
        key = claims["key"] or self.config.openai_key
        found = self.ask(request, url, key)
        # The key of a page may have stopped counting after it was given: once, with another one, and what that one is answered is
        # said. That of a program is theirs.
        if found.status_code == 401 and claims["page"] and self.payers and (
                other := self.renewed(found, claims["subject"], claims["project"], key)):
            key, found = other, self.ask(request, url, other)
        return found, key

    def ask(self, request: httpx.Request, url: str, key: str) -> httpx.Response:
        # Nothing else of the request goes on: none of its headers says anything to the platform.
        headers = {name: request.headers[name] for name in ("Content-Type", "Accept") if name in request.headers}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        # Only what has the delegated token of a service comes here.
        headers |= self.config.as_a_service()
        return self.client.send(self.client.build_request(request.method, url, headers=headers, content=request.read()), stream=True)

    def renewed(self, found: httpx.Response, subject: str, project: str, key: str) -> str:
        assert self.payers
        with contextlib.closing(found):
            found.read()                # whole, for who says it if there is no other key
            return self.payers.renewed(subject, project, key)

    def ended(self, key: str, of: str = "") -> str:
        """Why nothing more can be spent with a key. What is left is asked now: LiteLLM does not say when it is renewed."""
        try:
            return exhausted(self.source.who(key).limit, of)
        except (QueveError, httpx.HTTPError):
            return exhausted(None)

    def refusal(self, found: httpx.Response, key: str, *, own: bool) -> httpx.Response:
        """What the platform refuses, as it says it, but for what is about its key: that of the adapter (`own`) is a
        fault of its settings, not of the person, and its text may quote the key."""
        status = found.status_code
        if status in (403, 503) and withdrawn(found.read().decode("utf-8", "replace")):
            raise Unavailable(t("No GPU has that model now: try in a while."), "model_stopped")
        if status in (401, 403) and not own:
            raise QueveError(403, t("The platform does not let that model be used with this key."), "model_refused", type="permission_error")
        if status in (401, 403) or status >= 500 or status < 400:
            log.warning("the models answer %s%s", status, " to the key of the adapter (ADAPTER_OPENAI_KEY)" if status in (401, 403) else "")
            raise Unavailable(t("The models do not answer now: try in a moment."))
        text = found.read().decode("utf-8", "replace")
        if spent(text):
            text = json.dumps({"error": {"message": self.ended(key, over(text)), "type": "budget_exceeded", "param": None, "code": "quota_exceeded"}}, ensure_ascii=False)
        elif status == 400 and re.search(r"At most 0 image\(s\)|is not a multimodal model", text):
            # What vLLM says of an image that is sent to a model of text alone.
            text = json.dumps({"error": {"message": __getattr__("BLIND"), "type": "invalid_request_error", "param": None, "code": "model_without_images"}}, ensure_ascii=False)
        return httpx.Response(status, content=(text.replace(key, "…") if key else text).encode(), headers={
            "Content-Type": found.headers.get("Content-Type", "application/json"),
            **({"Retry-After": found.headers["Retry-After"]} if "Retry-After" in found.headers else {})})


def spent(text: str) -> bool:
    """Whether what the platform refuses is because nothing is left to spend: LiteLLM says it in English, with its figures."""
    try:
        return json.loads(text)["error"]["type"] == "budget_exceeded"
    except (ValueError, KeyError, TypeError):
        return False


def withdrawn(text: str) -> bool:
    """Whether what refuses is a model that queve-nano has stopped for a while, with its machine.
    It says so with a 503 and, before its 0.11, with a 403, as if it were not allowed."""
    return "Model is blocked" in text


class Local(httpx.BaseTransport):
    """The adapter as the transport of the connection of a service of this same process (queve_service.connection)."""

    def __init__(self, adapter: Adapter, service: str):
        self._adapter, self._service = adapter, service

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._adapter.handle(request, self._service)


def client_of_the_platform() -> httpx.Client:
    # Without the proxies nor the .netrc of the environment, and without following a redirection: the key goes nowhere else.
    return httpx.Client(timeout=TIMEOUT, trust_env=False, follow_redirects=False)
