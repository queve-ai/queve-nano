"""«Greetings» on the SDK (queve_service; docs/service-development-guide.md, 13): its three pieces and nothing else.

- **the service** (service = Service("hello")): its name, said once;
- **its route** (greetings_view): the context of each request (who, the project, what they may), the model of the chat
  on behalf of the person (the delegated token: the door charges them) and the greeting kept, which queve charges as a
  job of its immediate type (greeting: Jobs.immediate, with the characters kept; the service never says a cost);
- **its calls back** (service.receiver): project.deleting (its greetings go, and it says so), what is left of a project
  (hooks = ["remaining"]), its button in «Servicios IA» (contributions = ["service-buttons"]) and its type of job;
- **its type of job** (Greetings): ordered by the API of the jobs (hooks/jobs/greetings/create), with a part of
  batch.run, its size by concept (`units`: input and output tokens, which queve reserves each at its price) and its
  input files, and joined when its part ends (on_merge), which reads the outputs, writes the result by the public API
  with the credential of the process and returns what changes of the job (a JobUpdate).

Only a person greets: a token of management has no person on whose behalf to ask the model.
"""

from __future__ import annotations

import json
import math

from django.db import transaction
from queve_common.texts import texts_of
from queve_service import ACT, MEMBER, QueveError, Service, hooks
from queve_service.http import check_keys, json_body, ok, require_open, when

from .models import Greeting

SERVICE = "hello"           # its [[service]] in the manifest
GREETING = "greeting"       # its immediate type of job: a greeting kept
MAX_NAME = 80

MAX_NAMES = 100
MAX_TOKENS = 80


service = Service(SERVICE)
t = texts_of(__file__)
receiver = service.receiver


def prompt() -> str:
    """What the model is asked, in the language of who asks."""
    return t("Write a short and kind greeting, of one sentence, in English, for the person or the group that you are given.")


def greeting_json(greeting) -> dict:
    return {"id": greeting.pk, "name": greeting.name, "text": greeting.text, "created_at": when(greeting.created_at)}


@service.route(GET=MEMBER, POST=ACT)
def greetings_view(request, ctx, ref: str):
    project = ctx.project_or_refusal()
    if not ctx.offered:
        # Why: queve gives the detail to who manages the project, and a generic reason to a member.
        raise QueveError(404, t("The project does not offer «Greetings». {0}", ctx.offer_refusal).strip(), "not_offered")
    if request.method == "GET":
        greetings = Greeting.objects.filter(project_id=project.id)[:20]
        return ok({"greetings": [greeting_json(g) for g in greetings],
                   "can_greet": ctx.may(ACT) and project.is_active and ctx.person is not None, "max_name": MAX_NAME})
    require_open(project)
    body = json_body(request)
    check_keys(body, ("name",))
    name = str(body.get("name", "")).strip()
    if not name or len(name) > MAX_NAME:
        message = t("Write whom to greet, with {0} characters at most.", MAX_NAME)
        raise QueveError(400, message, "invalid_fields", fields={"greeting": {"name": [message]}})
    ctx.person_only()                   # only a person greets (its delegated token, asked here, on first use)
    # A refusal of the model (its quota, its limit) or the model not answering: the SDK gives it back as it is.
    text = ctx.models.chat([{"role": "system", "content": prompt()}, {"role": "user", "content": name}],
                           max_tokens=MAX_TOKENS).strip()
    # In the database of the service: in queve, "default" is that of the Governance, which it cannot open.
    with transaction.atomic(using=Greeting.objects.db):
        greeting = Greeting.objects.create(project_id=project.id, person=ctx.person.subject, name=name, text=text)
        # What it has done, charged by queve at the price of its manifest ([[job_type]] greeting): if queve refuses
        # it, the greeting is not kept.
        ctx.api.jobs.immediate(GREETING, params={"characters": len(text), "greeting": greeting.pk},
                               title=t("Greeting for {0}", name))
    return ok(greeting_json(greeting), 201)


# -- Its calls back ------------------------------------------------------------------------------------------------

@receiver.event("project.deleting")
def project_deleting(event) -> None:
    """Its greetings of the project go, and it says so; twice, without effect."""
    if event.project:
        Greeting.objects.filter(project_id=event.project).delete()
    service.confirm_deletion(event.project, event.id)


@receiver.event("person.deleted")
def person_deleted(event) -> None:
    """The account of a person was deleted: the greetings are of the project, and stay without who asked for them."""
    service.forget_person(event.subject)


@receiver.remaining
def remaining(project: str) -> int:
    return Greeting.objects.filter(project_id=project).count()


@receiver.contribution("service-buttons")
def service_buttons(project: str, subject: str, manage: bool) -> list[dict]:
    if not service.api().project(project).offers(SERVICE):
        return []
    # Its page by its name ([[page]] of its manifest): queve puts its address in each project.
    return [{"id": SERVICE, "title": t("Greetings"), "page": "hello_page", "note": t("At once")}]


# -- Its type of job -----------------------------------------------------------------------------------------------

def names_of(fields: dict) -> list[str]:
    given = fields.get("names") or []
    if isinstance(given, str):
        given = given.splitlines()
    names = [str(n).strip() for n in given if str(n).strip()]
    if not names:
        raise QueveError(400, t("At least one name is missing (a list in «names»)."), "missing_names")
    if len(names) > MAX_NAMES or any(len(n) > MAX_NAME for n in names):
        raise QueveError(400, f"Como mucho {MAX_NAMES} nombres, de {MAX_NAME} caracteres cada uno.", "too_many_names")
    return names


def tokens(names: list[str]) -> dict:
    """The size of the part by concept, in the units of the prices of its model ([[job_type.cost]]): the prompt and each
    name in, a greeting out at most; queve reserves each at its price. What it charges is what the model said."""
    return {"input_tokens": sum(math.ceil((len(prompt()) + len(n)) / 3) for n in names),
            "output_tokens": MAX_TOKENS * len(names)}


class Greetings(hooks.JobType):
    name = "greetings"

    def order(self, ctx, fields: dict, files: dict, estimate_only: bool):
        names = names_of(fields)
        model = ctx.models.default("chat")
        lines = "".join(json.dumps({"custom_id": str(i), "url": "/v1/chat/completions", "body": {
            "model": model, "max_tokens": MAX_TOKENS,
            "messages": [{"role": "system", "content": prompt()}, {"role": "user", "content": name}]}},
            ensure_ascii=False) + "\n" for i, name in enumerate(names))
        part = {"kind": "batch.run", "resource": model, "input": lines, "units": tokens(names)}
        if estimate_only:
            return [hooks.Part("batch.run", model, units=tokens(names))]
        return ctx.api.jobs.create(self.name, title=t("Greetings for {0} people", len(names)), params={"names": len(names)},
                                   parts=[part],
                                   inputs={"input/names.json": json.dumps(names, ensure_ascii=False).encode()})

    def on_merge(self, call) -> hooks.JobUpdate:
        job_id = call.job["id"]
        names = json.loads(call.jobs.read(job_id, "input/names.json"))
        greetings = []
        for _, output in call.jobs.outputs(job_id, "batch.run"):
            for raw in output.read().decode().splitlines():
                record = json.loads(raw)
                body = (record.get("response") or {}).get("body") or {}
                text = "" if record.get("error") else body["choices"][0]["message"]["content"].strip()
                greetings.append({"name": names[int(record["custom_id"])], "greeting": text})
        results = {
            "txt": call.jobs.write(job_id, "result/greetings.txt",
                                   "".join(f"{g['name']}: {g['greeting']}\n" for g in greetings)),
            "json": call.jobs.write(job_id, "result/greetings.json", json.dumps(greetings, ensure_ascii=False))}
        return hooks.JobUpdate(results=results,
                               params={**call.job["params"], "greeted": sum(1 for g in greetings if g["greeting"])})


receiver.job_type(Greetings.name, Greetings)
