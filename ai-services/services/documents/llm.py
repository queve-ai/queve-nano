"""The models of the documents service, by the SDK (queve_service; docs/design/documents.md): the embeddings of
the questions and the reranker with the key of the platform (service.models_for: its searches, for everyone; on a
platform that gives it none, whoever asks pays them), and the answers on behalf of who pays them (the context of the request, ctx.models: a member of the project of the assistant,
or its public use, anonymous-access@1).

The keys never reach the browser.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass

from django.conf import settings
from queve_service import Context, QueveError, Refused

from .sdk import service as _service
from .texts import t

log = logging.getLogger("documents.llm")
SERVICE = "documents"


class GatewayError(Exception):
    """The models refused or failed; `message` is for the person when `status` is 400, 422 (the quota that ran out) or
    429."""

    def __init__(self, message: str, status: int = 502, retry_after: int = 0, code: str = ""):
        super().__init__(message)
        self.message, self.status, self.retry_after, self.code = message, status, retry_after, code


def _error(e: QueveError) -> GatewayError:
    """A refusal (Refused) or a failure (Unavailable) of the SDK, as the documents tell it."""
    retry = int((getattr(e, "headers", None) or {}).get("Retry-After") or 0) if isinstance(
        getattr(e, "headers", None), dict) else 0
    if isinstance(e, Refused):
        return GatewayError(e.message or f"HTTP {e.status}", e.status, retry)
    return GatewayError(e.message or str(e), e.status if e.status >= 500 else 502, retry, e.code)


@dataclass(frozen=True)
class Payer:
    """Who pays an answer: always a project, by the models of the SDK on behalf of a member (the context of the
    request in the project of the assistant: inside their own limits), or, `public`, the part of its quota that the
    project has for everyone else (the context of whoever is not a member, seen as a visitor)."""

    ctx: Context | None = None
    project: str = ""
    subject: str = ""
    public: bool = False

    @property
    def models(self):
        if self.ctx is None:
            raise GatewayError(t("It is not known who pays for this answer."), 403)
        return self.ctx.models


def payer_of(ctx, project: str, subject: str = "", *, public: bool = False) -> Payer:
    """The payer of an answer in `project`: the context of the request there (that of its route, or the same request
    in that project: ctx.within)."""
    if ctx is not None and (ctx.project is None or ctx.project.id != project):
        try:
            ctx = ctx.within(project)
        except QueveError:
            ctx = None
    return Payer(ctx, project, subject, public)


def service():
    """The models of the searches: those of the platform or, without its key, of who asks."""
    from . import governance

    return _service.models_for(governance.current.get())


def embed(texts: list[str], *, query: bool = True) -> list[list[float]]:
    prefix = settings.DOCUMENTS_QUERY_PREFIX if query else settings.DOCUMENTS_PASSAGE_PREFIX
    try:
        return service().embeddings([prefix + t for t in texts], model=settings.DOCUMENTS_EMBEDDING_MODEL)
    except QueveError as e:
        raise _error(e) from None


_rerank_down_until = 0.0     # monotonic time until which the reranker is not asked (it failed)


def reranker() -> str:
    """The model that orders what a search finds. "" if there is none here, or if whoever asks pays the search and their project
    does not allow it (its context does not name it): who manages an expert knows (search.lacking)."""
    from . import governance

    ctx = governance.current.get()
    paid = ctx is not None and ctx.defaults and not _service.connection.platform_key
    return "" if paid and "rerank" not in ctx.defaults else settings.DOCUMENTS_RERANK_MODEL


def rerank(query: str, documents: list[str]) -> list[float] | None:
    """Relevance of each document for the query, or None if the reranker is not available
    (the search then keeps the order of the fusion and does not apply the threshold, and the answer says so).

    A failure is an error of the service (nobody watches each answer), and for DOCUMENTS_RERANK_RETRY_AFTER seconds
    the searches go without it instead of each waiting for its timeout."""
    global _rerank_down_until
    if not documents:
        return []
    model = reranker()
    if not model:
        return None
    if time.monotonic() < _rerank_down_until:
        return None
    models = None
    try:
        models = service()
        return models.rerank(query, documents, model=model)
    except QueveError as e:
        if isinstance(e, Refused) and (models is None or not models.platform):
            # Their limit, not a failure of the reranker: the others go on with it.
            log.warning("the reranker refuses who asks (%s): their search goes without it", e.status)
            return None
        _rerank_down_until = time.monotonic() + settings.DOCUMENTS_RERANK_RETRY_AFTER
        log.error("reranker not available (%s): searches go without it for %.0f s", e.status,
                  settings.DOCUMENTS_RERANK_RETRY_AFTER)
        return None


# The types of request of the notebooks that the catalog of compute may send without reasoning (docs/design/
# notebooks.md, 8.4): the materials and the script of the audio overview, and the chat with the sources whole.
NOTEBOOK_MATERIALS = "notebook-materials"
NOTEBOOK_CHAT = "notebook-chat"


def without_reasoning(request: str, model: str) -> dict:
    """The fields that ask `model` not to reason in a request of that type, if the catalog of compute of queve says so
    (Models.without_reasoning of the SDK); none if queve does not answer now: the request goes as the model does."""
    try:
        return service().without_reasoning(request, model)
    except QueveError as e:
        log.warning("without the reasoning of %s (%s): queve did not say it (%s)", model, request, e.status)
        return {}


def complete(payer: Payer, model: str, messages: list[dict], max_tokens: int = 300) -> tuple[str, dict]:
    try:
        return payer.models.chat(messages, model=model, max_tokens=max_tokens, temperature=0.1), {}
    except QueveError as e:
        raise _error(e) from None


def stream(payer: Payer, model: str, messages: list[dict], max_tokens: int, **params) -> Iterator[dict]:
    """Streamed answer: yields {"delta": text} and, at the end, {"usage": {...}}. `params`, more fields of the request
    (those of without_reasoning)."""
    try:
        yield from payer.models.stream(messages, model=model, max_tokens=max_tokens, temperature=0.1, **params)
    except QueveError as e:
        raise _error(e) from None


def turn(payer: Payer, model: str, messages: list[dict], tools: list[dict] | None, max_tokens: int) -> Iterator[dict]:
    """One turn of the agent of the experts (agent.py): {"reasoning"}, {"delta"}, {"tool_calls"} and {"usage"}."""
    try:
        yield from payer.models.turn(messages, tools=tools, model=model, max_tokens=max_tokens, temperature=0.1)
    except QueveError as e:
        raise _error(e) from None
