"""The API of each service of this process for the others (peers@1; queve_service.peers): its views, without the network and without
an address that anybody else can ask (urls.py does not have them)."""

from __future__ import annotations

from functools import cache

import httpx
from django.test import RequestFactory
from django.urls import Resolver404, URLResolver
from django.urls.resolvers import RegexPattern
from queve_common.texts import texts_of
from queve_service import web
from queve_service.deployed.urls import of_services
from queve_service.errors import QueveError

import adapter as adapters

t = texts_of(__file__)


@cache
def _routes() -> URLResolver:
    return URLResolver(RegexPattern("^/"), of_services("internal"))


class Peers:
    """An optional part of the contract (adapter.Extension)."""

    capabilities = ("peers@1",)

    def answer(self, request: httpx.Request, here: str) -> httpx.Response | None:
        # `here`: only a service of this process asks.
        return ask(request, here) if here and adapters.PEER.match(request.url.path) else None


def ask(request: httpx.Request, caller: str) -> httpx.Response:
    path = request.url.path
    asked = path.split("/")[2]
    try:
        found = _routes().resolve(path)
    except Resolver404:
        raise QueveError(404, t("The service «{0}» is not here, or does not have that route.", asked), "not_found") from None
    # Each service has a credential of its own: the one that is asked gets its own, and who asks is `caller`, whatever the request says.
    # Of the request, only the token of the person.
    given = {"X-Queve-Service-Token": web.connection(asked).credential, "X-Queve-Service": caller}
    if "authorization" in request.headers:
        given["Authorization"] = request.headers["authorization"]
    query = request.url.query.decode()
    answer = found.func(RequestFactory().generic(request.method, f"{path}{'?' if query else ''}{query}", data=request.read(),
                                                 content_type="application/json", headers=given), *found.args, **found.kwargs)
    return httpx.Response(answer.status_code, headers=dict(answer.items()), content=answer.content)
