"""The adapter of this process (adapter.py), and the connection of each service to it: its transport is the adapter itself, so
nothing leaves the process and the adapter asks it no credential. The one that it has, made in each start, is for its calls back (events.py,
jobs/distribution.py): only its own receiver knows it, and nobody outside the process can make one."""

from __future__ import annotations

import logging
import os
import secrets
from collections.abc import Mapping
from dataclasses import replace
from functools import cache
from typing import cast

from django.conf import settings
from queve_service import features, pages, web
from queve_service.capabilities import Capabilities, manifest_of
from queve_service.connection import Connection

import adapter as adapters
import sources
from identities import Identities

from . import events, offers, payers, peers
from .availability import Availability
from .jobs import work as jobs
from .jobs.api import Api
from .jobs.work import Work

log = logging.getLogger("queve.services")

# The optional parts of the contract that this place has (Adapter.capabilities), said before it is made: what each service offers, which
# the adapter wants to know, depends on them.
HAS = {"pages@1", "events@1", "own-pages@1", "federated-identity@1", "peers@1", "jobs@1", "files@1"}

# What the chat of queve asks of the models and LibreChat has no piece for here, or does not need (chat_setup.py): a project that does not
# allow one of these has its chat all the same.
UNUSED = {"chat": {"reasoning", "embedding", "rerank", "stt", "tts"}}


class OwnPages:
    """The container serves the pages of the services at their addresses, and gives them the token of the person of the session."""

    capabilities = ("own-pages@1",)

    def answer(self, request, here: str) -> None:
        return None


def _said(service: str) -> list[dict]:
    """The [[service]] of the manifest of a service, with what they use here of the models."""
    unused = UNUSED.get(service, set())
    return [{**said, "uses": [use for use in said.get("uses", ()) if use not in unused]} for said in manifest_of(service)["service"]]


def _made(said: dict) -> bool:
    """Whether somebody makes here what a [[service]] cannot do without: one of video, in a place without a model of video, is not offered."""
    models = offers.models(os.environ)
    return all(adapters.serving(use, models) for use in adapters.needed_uses(said))


def offered(service: str) -> dict[str, dict]:
    """The [[service]] of the manifest of a service that can be used here, by their identifier: those whose features are on (start), with
    a model for what they need."""
    return {s["id"]: s for s in _said(service) if ("feature" not in s or features.enabled(s["feature"])) and _made(s)}


def _features(environ: Mapping[str, str]) -> None:
    """Those of the services. One that no manifest declares is of a GPU service of queve: `video` and `music` are on where there is a model for
    them, and `ocr` (gpu-services/ocr), which here is a tool, where there is one. That of something that is not made here is off. The Batch
    API is that of the queue (jobs/calls.py)."""
    manifests = [manifest_of(service) for service in settings.HOSTED_SERVICES]
    declared = [said for service in settings.HOSTED_SERVICES for said in _said(service) if "feature" in said]
    made = {said["feature"] for said in declared if _made(said)}
    here = {feature["name"] for manifest in manifests for feature in manifest.get("feature", [])}
    models = {name for name in made - here if features.from_environment(name)}
    without = {said["feature"] for said in declared} - made
    tools = {"ocr"} & set(jobs.load(environ).tools or ())
    features.use(((features.of(manifests, environ, HAS.__contains__) | models | tools | {"batch_api"}) - without).__contains__)


@cache
def adapter() -> adapters.Adapter:
    config = adapters.load(os.environ, here={app: offered(app) for app in settings.HOSTED_SERVICES})
    if away := offers.nowhere(os.environ, config.models):
        log.warning("ADAPTER_MODELS names %s, which this platform only makes in batches: they are not offered without ADAPTER_BATCHES_URL",
                    ", ".join(sorted(away)))
        config = replace(config, models={name: model for name, model in config.models.items() if name not in away})
    client = adapters.client_of_the_platform()
    source = adapters.source_of(os.environ, config, client)
    who_pays: payers.Payers
    if isinstance(source, sources.Fixed):
        who_pays = payers.OnePerson(source)
    elif isinstance(source, sources.Nano) and settings.APPLICATIONS_URL:
        who_pays = payers.Applications(client, config.secret, source)
    else:
        who_pays = payers.PastedKeys(source, client, config.secret)
    made = adapters.Adapter(config, source, client, who_pays, origin=settings.SERVICES_URL)
    # Only queve-nano says to the applications that it has registered which projects no longer exist, and all those of a person.
    asks = who_pays if isinstance(who_pays, payers.Applications) else None
    found = events.Events(made, asks.deleted if asks else None)
    made.on_change.append(found.changed)
    if asks:
        asks.told = found.of_a_person
    made.extensions += [found, OwnPages(), Identities(made), peers.Peers()]
    return made


@cache
def availability() -> Availability:
    return Availability(adapter().client, adapter().config)


def missing(service: str) -> dict[str, dict]:
    """Those of a manifest that nobody makes here, since there is no model for them: who manages a project knows that they exist."""
    here = offered(service)
    return {s["id"]: s for s in _said(service) if s["id"] not in here and not _made(s)}


def the_events() -> events.Events:
    return next(e for e in adapter().extensions if isinstance(e, events.Events))


def identities() -> Identities:
    return next(e for e in adapter().extensions if isinstance(e, Identities))


@cache
def work() -> Work:
    """The queue of this process (jobs/). Its threads are started by the server (wsgi.py), not by a command."""
    # The requests that give way are of queve-nano: another API may refuse what it does not know.
    made = Work(adapter(), who_pays(), jobs.load(os.environ), gives_way=settings.KEYCLOAK)
    made.stopped = availability().stopped
    return made


@cache
def jobs_api() -> Api:
    return Api(work())


def who_pays() -> payers.Payers:
    return cast(payers.Payers, adapter().payers)


def start() -> None:
    _features(os.environ)
    pages.on_a_platform_with(HAS)
    adapter().extensions.append(jobs_api())
    adapter().as_jobs, adapter().only_as_jobs = jobs_api().as_jobs, isinstance(adapter().source, sources.Nano)
    the_events().jobs = work()
    assert set(adapter().capabilities()) - {"marking@1"} == HAS              # that one, while its executors say that they mark
    for service in settings.HOSTED_SERVICES:
        if lacking := sorted(Capabilities(manifest_of(service)).declared - HAS):
            log.warning("%s does without %s, which this place does not have", service, ", ".join(lacking))
        web.use(service, Connection("http://adapter", "http://adapter/api/openai/v1", secrets.token_urlsafe(24), service,
                                    manifest=manifest_of(service), events_key=secrets.token_urlsafe(24), platform_key="", transport=adapters.Local(adapter(), service)))
