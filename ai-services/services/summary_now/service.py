"""«Summarize by API» on the SDK (queve_service): level 1 of the tutorial (docs/service-tutorial/1-immediate.md).

One route of the API of queve, POST /api/queve/v1/summary_now: the text of the person goes to the model of the chat on
their behalf (ctx.models.chat, with their delegated token), and its summary comes back. The door of queve measures the
tokens of the model and charges them to the person in their project, at the price of the model: the service charges
nothing of its own, nor says any cost.
"""

from __future__ import annotations

from queve_common.texts import texts_of
from queve_service import ACT, QueveError, Service
from queve_service.http import check_keys, json_body, ok, require_open

SERVICE = "summary_now"     # its [[service]] in the manifest, and its app
MAX_TEXT = 6000             # characters of a text summarised at once
MAX_TOKENS = 300            # the most that a summary takes, in tokens of the model
PROMPT = ("Summarize the text that you are given in its own language, in a short paragraph that is faithful to it: add nothing that "
          "the text does not say.")

service = Service(SERVICE)
t = texts_of(__file__)


def messages(text: str) -> list[dict]:
    """What the model is asked: the instruction, and the text."""
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]


def text_of(body: dict) -> str:
    text = str(body.get("text", "")).strip()
    if not text:
        raise QueveError(400, t("The text to summarize is missing («text»)."), "missing_text")
    if len(text) > MAX_TEXT:
        raise QueveError(400, t("The text has {0} characters; at once, {1} are summarized at most.", len(text), MAX_TEXT),
                         "text_too_long")
    return text


# keys=True: the key of API of a member (a program) or their token of context (a page), in the project of the key or of
# the token; person=True: only a person, who pays the model; ACT: an active member of the project.
@service.route(project="", keys=True, person=True, POST=ACT)
def summary_view(request, ctx):
    project = ctx.project_or_refusal()
    if not ctx.offered:
        raise QueveError(404, t("The project does not offer «Summarize». {0}", ctx.offer_refusal).strip(), "not_offered")
    require_open(project)
    body = json_body(request)
    check_keys(body, ("text",))
    text = text_of(body)
    # A refusal of the model (the quota of the person, their limit) or the model not answering: the SDK gives it back
    # as queve said it, with its status.
    summary = ctx.models.chat(messages(text), max_tokens=MAX_TOKENS).strip()
    return ok({"summary": summary, "characters": len(text)})
