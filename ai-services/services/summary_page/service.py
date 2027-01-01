"""«Summarize» on the SDK (queve_service): level 3 of the tutorial (docs/service-tutorial/3-page.md).

What level 2 had (its route POST /api/queve/v1/summary_page for a short text at once, and its type of job for a long
text, in the queue of queve) and its page in each project ([[page]] of the manifest: frontend/, in React), which asks
both with the token of context of the person:

- **the summary as the model writes it:** with "stream": true, the route answers in Server-Sent Events, a piece of the
  summary at a time (ctx.models.stream), instead of the whole summary at the end;
- **the jobs of the person:** the page lists them by the public API of queve (GET /api/queve/v1/jobs?type=summary_page),
  and orders them there too (POST /api/queve/v1/jobs);
- **the model that the person chooses** (GET /api/queve/v1/summary_page/models), between those that serve for it
  (`model_needs` of the manifest), with what each one is and what it costs; without choosing, the one by default;
- **its button** in «AI services» of each project that offers it (contributions = ["service-buttons"]), which takes to
  the page.
"""

from __future__ import annotations

import itertools
import json
import math

from django.http import StreamingHttpResponse
from queve_common.texts import texts_of
from queve_service import ACT, QueveError, Service, hooks
from queve_service.http import check_keys, json_body, ok, require_open

SERVICE = "summary_page"   # its [[service]] in the manifest, and its app
MAX_TEXT = 6000             # characters of a text summarised at once
MAX_TOKENS = 300            # the most that a summary takes, in tokens of the model
PROMPT = ("Summarize the text that you are given in its own language, in a short paragraph that is faithful to it: add nothing that "
          "the text does not say.")
JOB_TYPE = SERVICE          # its [[job_type]]: named as the service, so as not to clash with that of another
MAX_LONG = 200_000          # characters of a text for the queue
PIECE = MAX_TEXT            # each piece of a long text, summarised apart

service = Service(SERVICE)
t = texts_of(__file__)
receiver = service.receiver


def messages(text: str) -> list[dict]:
    """What the model is asked: the instruction, and the text."""
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]


def text_of(body: dict) -> str:
    text = str(body.get("text", "")).strip()
    if not text:
        raise QueveError(400, t("The text to summarize is missing («text»)."), "missing_text")
    if len(text) > MAX_TEXT:
        raise QueveError(400, t("The text has {0} characters; at once, {1} are summarized at most. "
                              "Order it in the queue (by API, POST /api/queve/v1/jobs with «type»: «{2}»).", len(text), MAX_TEXT, JOB_TYPE),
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
    check_keys(body, ("text", "stream", "model"))
    text = text_of(body)
    model = ctx.models.pick("chat", str(body.get("model") or ""))
    if body.get("stream"):
        return streamed(ctx.models.stream(messages(text), model=model, max_tokens=MAX_TOKENS))
    # A refusal of the model (the quota of the person, their limit) or the model not answering: the SDK gives it back
    # as queve said it, with its status.
    summary = ctx.models.chat(messages(text), model=model, max_tokens=MAX_TOKENS).strip()
    return ok({"summary": summary, "characters": len(text)})


@service.route(project="", keys=True, person=True, GET=ACT)
def models_view(request, ctx):
    """The models between which the person may choose, the one by default first."""
    ctx.project_or_refusal()
    if not ctx.offered:
        raise QueveError(404, t("The project does not offer «Summarize». {0}", ctx.offer_refusal).strip(), "not_offered")
    return ok({"object": "list", "data": [option.json() for option in ctx.models.options("chat")]})


def event(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def streamed(answer) -> StreamingHttpResponse:
    """The summary as the model writes it, in Server-Sent Events: {"delta": text} for each piece and {"done": true} at
    the end. The first piece is read before answering: what the model refuses (the quota, a limit) is still an error
    with its status, as without "stream"; what breaks later, {"error": message}, since the answer has already started."""
    first = next(answer, None)

    def events():
        try:
            for piece in itertools.chain([first] if first else [], answer):
                if "delta" in piece:
                    yield event({"delta": piece["delta"]})
            yield event({"done": True})
        except QueveError as e:
            yield event({"error": e.message})

    response = StreamingHttpResponse(events(), content_type="text/event-stream; charset=utf-8")
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"        # the proxy passes each piece on as it comes
    return response


# -- Its button in «AI services» ----------------------------------------------------------------------------------

@receiver.contribution("service-buttons")
def service_buttons(project: str, subject: str, manage: bool) -> list[dict]:
    """The button of its page in the projects that offer it: its page by its name ([[page]] of the manifest)."""
    if not service.api().project(project).offers(SERVICE):
        return []
    return [{"id": SERVICE, "title": t("Summarize"), "page": "summary_page", "note": t("At once or in the queue")}]


# -- Its type of job: a long text, in the queue --------------------------------------------------------------------

def pieces(text: str) -> list[str]:
    """The long text in pieces of PIECE characters, each one summarised apart."""
    return [text[start:start + PIECE] for start in range(0, len(text), PIECE)]


def tokens(chunks: list[str]) -> dict:
    """The size of the part by concept, in the units of the prices of its model ([[job_type.cost]]): the instruction
    and each piece in (about three characters a token), a summary out at most. queve reserves each one at its price,
    and charges what the model said."""
    return {"input_tokens": sum(math.ceil((len(PROMPT) + len(c)) / 3) for c in chunks),
            "output_tokens": MAX_TOKENS * len(chunks)}


class LongSummary(hooks.JobType):
    name = JOB_TYPE

    def order(self, ctx, fields: dict, files: dict, estimate_only: bool):
        """POST /api/queve/v1/jobs with its type: queve has already checked that the project offers it. What is wrong,
        a QueveError: the job is not ordered, and queve gives the person its message and its code."""
        text = str(fields.get("text", "")).strip()
        if not text:
            raise QueveError(400, t("The text to summarize is missing («text»)."), "missing_text")
        if len(text) <= MAX_TEXT:
            # The same as the route, later: queve gives it without a type of job (Prefer: respond-async to the route).
            raise QueveError(400, t("A text of up to {0} characters is summarized at once, without the queue.", MAX_TEXT),
                             "text_too_short")
        if len(text) > MAX_LONG:
            raise QueveError(400, t("The text has {0} characters; at most, {1}.", len(text), MAX_LONG), "text_too_long")
        model = ctx.models.pick("chat", str(fields.get("model") or ""))
        chunks = pieces(text)
        if estimate_only:
            # What it would order, without ordering it: queve prices it.
            return [hooks.Part("batch.run", model, units=tokens(chunks))]
        # Its part: the requests to the model, one line each as in the Batch API, which the workers run.
        lines = "".join(json.dumps({"custom_id": str(i), "url": "/v1/chat/completions",
                                    "body": {"model": model, "max_tokens": MAX_TOKENS, "messages": messages(chunk)}},
                                   ensure_ascii=False) + "\n" for i, chunk in enumerate(chunks))
        return ctx.api.jobs.create(self.name, title=t("Summary of a text of {0} characters", len(text)),
                                   params={"characters": len(text), "pieces": len(chunks)},
                                   parts=[{"kind": "batch.run", "resource": model, "input": lines,
                                           "units": tokens(chunks)}])

    def on_merge(self, call) -> hooks.JobUpdate:
        """Its part ended: the summary of each piece, in their order, is the result of the job (result/summary.txt).
        If the model summarised none, a QueveError: queve fails the job with its message."""
        job_id = call.job["id"]
        summaries = {}
        for _, output in call.jobs.outputs(job_id, "batch.run"):
            for raw in output.read().decode().splitlines():
                record = json.loads(raw)
                if not record.get("error"):
                    body = record["response"]["body"]
                    summaries[int(record["custom_id"])] = body["choices"][0]["message"]["content"].strip()
        if not summaries:
            raise QueveError(502, t("The model did not summarize any part of the text."), "nothing_summarized")
        text = "\n\n".join(summaries[i] for i in sorted(summaries))
        return hooks.JobUpdate(results={"txt": call.jobs.write(job_id, "result/summary.txt", text)},
                               params={**call.job["params"], "summarized": len(summaries)})


receiver.job_type(JOB_TYPE, LongSummary)
