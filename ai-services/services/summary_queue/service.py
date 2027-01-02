"""«Summarize by API, with a queue» on the SDK (queve_service): level 2 of the tutorial (docs/service-tutorial/2-queue.md).

What level 1 had, its route POST /api/queve/v1/summary_queue for a short text at once, and a type of job of its own for a
long text, in the queue of queve (the deferred mode):

- **it is ordered by the public API of queve** (POST /api/queve/v1/jobs with "type": "summary_queue" and its "text"):
  queve asks the service (hooks/jobs/summary_queue/create, the `order` of LongSummary), which checks the text, refuses
  what is wrong (a QueveError: `refused` in its answer, which queve gives to the person) and orders the job with one
  part of batch.run, a summary of each piece of the text by the model of the chat;
- **queve runs it** when there is room, charges what the model measured at its deferred price, and calls `on_merge` when
  its part ends: the service joins the summaries of the pieces into the result of the job;
- **who ordered it follows it** by the public API of queve (GET /api/queve/v1/jobs/<id>, and its result in
  /api/queve/v1/jobs/<id>/result), and in the page of the job in queve.
"""

from __future__ import annotations

import json
import math

from queve_common.texts import texts_of
from queve_service import ACT, QueveError, Service, hooks
from queve_service.http import check_keys, json_body, ok, require_open

SERVICE = "summary_queue"   # its [[service]] in the manifest, and its app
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
                              "Order it in the queue: POST /api/queve/v1/jobs with «type»: «{2}».", len(text), MAX_TEXT, JOB_TYPE),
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
        model = ctx.models.default("chat")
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
