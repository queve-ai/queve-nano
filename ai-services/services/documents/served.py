"""The experts with «API access» as models of the API compatible with OpenAI (docs/design/documents.md, 12):
`expert-<identifier>` in /api/openai/v1, with the key of a member, so that any application that admits «a
provider compatible with OpenAI» can ask them without code of its own.

- Which: those of a project that offers the experts, open, with «API access» and some published
  document. A member's key sees those of the project and their own personal ones.
- The gateway does not have them: the documents serve them by the SDK (capability served-models@1: its
  [[served_models]], the hook served-models in receiver.py and the route of internal.py), and the door sends each
  request of one of them straight here with a token of context of who asks, which the decision gives it (served_by;
  docs/design/custom-services.md, 1.2), so a change of an expert applies at once.
- The answer is that of its page (service.ask), with the person of the key: what it can read, at the
  expense of their part of the quota. The citations go in the text as links to the viewer of queve, and in
  `queve.sources`.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator

from django.conf import settings

from queve_service import features
from . import openai_format as served

from . import governance, service
from .access import Identity, visible_collection
from .models import Collection
from .texts import t

log = logging.getLogger("documents.served")
PREFIX = "expert-"
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
OPEN_CITATION = re.compile(r"\[[\d,\s]*")
# The status of the errors of an answer (service.ask: the code of its error event), as in the REST API; the quota
# that ran out, as LiteLLM 1.114.1 answers a budget that ran out (422 budget_exceeded, with when it renews).
ANSWER_STATUS = {"chat_closed": 409, "no_documents": 409, "quota_exhausted": 422, "busy": 503, "model_stopped": 503, "not_offered": 403,
                 "unavailable": 502}
ANSWER_TYPES = {"quota_exhausted": "budget_exceeded"}


def answer_error(event: dict):
    """The error event of an answer (service.ask) as the error of OpenAI that the client reads, with its Retry-After."""
    code = event.get("code") or "unavailable"
    response = served.error(ANSWER_STATUS.get(code, 502), event["message"], code,
                            ANSWER_TYPES.get(code, "invalid_request_error"))
    if event.get("retry_after"):
        response["Retry-After"] = str(event["retry_after"])
    return response


def name_of(collection: Collection) -> str:
    return PREFIX + collection.slug


def _served(projects=None) -> list[Collection]:
    
    active = governance.active_projects([governance.project_id(p) for p in projects] if projects is not None else None)
    qs = governance.attach_projects(Collection.objects.experts().filter(
        api_access=True, project_id__in=active, documents__current_version__isnull=False).distinct())
    return [c for c in qs if c.project is not None and c.is_available
            and governance.offers(c.project, governance.EXPERTS)]


def models_of(project, person=None) -> list[str]:
    """The models of the experts of the project (a Project of the SDK); with `person` (a subject), those that that person
    can use: the experts of the project and their own personal ones (the hook served-models)."""
    if not features.enabled("documents") or project is None or not project.is_active:
        return []
    experts = _served([project])
    if person is not None:
        experts = [c for c in experts if not c.is_personal or governance.is_person(c.created_by, person)]
    return [name_of(c) for c in experts]


# -- The answer ---------------------------------------------------------------------------------------

def _text(content) -> str:
    if isinstance(content, list):
        return " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") == "text")
    return content if isinstance(content, str) else ""


class Citations:
    """[1] and [1, 2] become links to the viewer of queve, also while the text arrives by parts: what may still
    be a citation waits for its end."""

    def __init__(self, sources: list[dict]):
        self.urls = {s["n"]: s["url"] for s in sources if s.get("url")}
        self.pending = ""

    def _link(self, match: re.Match) -> str:
        numbers = [int(n) for n in re.split(r"\s*,\s*", match.group(1))]
        if not all(n in self.urls for n in numbers):
            return match.group(0)
        return "".join(f"[{n}]({self.urls[n]})" for n in numbers)

    def feed(self, text: str) -> str:
        self.pending += text
        out = ""
        while self.pending:
            start = self.pending.find("[")
            if start < 0:
                out, self.pending = out + self.pending, ""
                break
            out, self.pending = out + self.pending[:start], self.pending[start:]
            found = CITATION.match(self.pending)
            if found:
                out, self.pending = out + self._link(found), self.pending[found.end():]
            elif OPEN_CITATION.fullmatch(self.pending) and len(self.pending) < 40:
                break                  # it may still be a citation
            else:
                out, self.pending = out + self.pending[0], self.pending[1:]
        return out

    def flush(self) -> str:
        out, self.pending = self.pending, ""
        return out


def _sources(items: list[dict]) -> list[dict]:
    public = getattr(settings, "PUBLIC_URL", "")        # of queve; alone, none
    return [{**s, "url": public + s["url"] if str(s.get("url", "")).startswith("/") else s.get("url")} for s in items]


def served_models(project: str, subject: str, model: str):
    """The hook served-models: the models of the experts that the person may ask in the project, or, with `model`,
    whether it is one of them."""
    found = models_of(governance.project(project), subject or None)
    return (model in found) if model else found


def chat_completions(request, ctx):
    """POST /chat/completions of a model expert-<id> (service.served_urls), for the person of the context in its
    project (an active member of an active project)."""
    import json

    from .governance import current, person_of

    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        return served.error(400, t("The body is not valid JSON."), "invalid_json")
    if ctx.person is None or ctx.project is None or not ctx.role:
        return served.error(403, t("Only the members of the project ask its experts."), "forbidden",
                            "permission_error")
    token = current.set(ctx)
    try:
        return complete(ctx.project, person_of(ctx), body if isinstance(body, dict) else {})
    finally:
        current.reset(token)


def complete(project, person, body: dict):
    """The answer of a model expert-<id> for the person in their project (an active member of an active project)."""
    model = str(body.get("model"))
    identity = Identity(person, channel="api", within=project.id)
    slug = model[len(PREFIX):]
    collection = Collection.objects.experts().filter(slug=slug, project_id=project.id, api_access=True).first()
    if collection is None or visible_collection(identity, slug) is None:
        return served.error(404, t("That expert does not exist or has no «API access»."), "model_not_found")
    messages = body.get("messages") if isinstance(body.get("messages"), list) else []
    # The instructions are those of the expert: those of the client (system) do not count.
    turns = [{"role": x.get("role"), "content": _text(x.get("content"))} for x in messages
             if isinstance(x, dict) and x.get("role") in ("user", "assistant")]
    if not turns or turns[-1]["role"] != "user" or not turns[-1]["content"].strip():
        return served.error(400, t("The last message has to be the question (role: user)."), "invalid_question")
    question, history = turns[-1]["content"].strip(), turns[:-1]
    if message := service.question_error(question, history):
        return served.error(400, message, "invalid_question")
    events = service.ask(identity, service.Scope(collection), question, service.clean_history(history))
    first = next(events, None)
    if first is None or first["type"] == "error":
        found = first or {"message": t("It could not answer."), "code": "unavailable"}
        return answer_error(found)
    state = {"sources": [], "found": False, "usage": None}

    def parts() -> Iterator[str]:
        # The text waits for the sources: the answer in one step gives them first, the agent (5.4) after its text,
        # once it has checked its citations.
        citations, held = None, []
        for event in [first, *events]:
            kind = event["type"]
            if kind == "sources":
                state["sources"] = _sources(event["sources"])
                citations = Citations(state["sources"])
                if held:
                    yield citations.feed("".join(held))
                    held = []
            elif kind == "delta" and citations is None:
                held.append(event["text"])
            elif kind == "delta":
                yield citations.feed(event["text"])
            elif kind == "error":
                yield (citations.flush() if citations else "".join(held)) + f"\n\n{event['message']}"
                held = []
            elif kind == "done":
                state["found"] = bool(event.get("found"))
                usage = event.get("usage") or {}
                state["usage"] = served.usage_of(usage.get("input_tokens", 0), usage.get("output_tokens", 0))
        yield citations.flush() if citations else "".join(held)

    def end() -> dict:
        return {"usage": state["usage"], "queve": {"sources": state["sources"], "found": state["found"]}}

    if body.get("stream"):
        include = bool((body.get("stream_options") or {}).get("include_usage"))
        return served.stream(model, parts(), end, include)
    text = "".join(parts())
    last = end()
    return served.completion(model, text, last.pop("usage"), **last)
