"""Its folder of orders (KEEPER_ORDERS): a file «stuck» there, and it does not delete; «full», and its check is wrong. What it is called,
each a line of heard.jsonl, which the other service also writes."""

import json
import os
from pathlib import Path

from django.http import JsonResponse
from queve_service import ACT, MEMBER, Service

service = Service("keeper")
receiver = service.receiver
ORDERS = Path(os.environ.get("KEEPER_ORDERS", "/nowhere"))


def heard(who: str, what: str, **more) -> None:
    with (ORDERS / "heard.jsonl").open("a") as f:
        f.write(json.dumps({"who": who, "what": what, **more}) + "\n")


@service.route(GET=MEMBER, POST=ACT, keys=True)
def notes(request, ctx, ref):
    project = ctx.project_or_refusal()
    if request.method == "POST":
        given = json.loads(request.body)
        service.files.save(project.id, f"notes/{given['note']}", given["text"].encode(), subject=ctx.person.subject)
        service.emit("note.kept", project.id, {"note": given["note"], **given.get("more", {})})
    text = request.GET.get("note")
    return JsonResponse({"project": project.id, "offers": [s for s in ("notes", "albums", "follower") if project.offers(s)],
                         "why": project.refusal("albums"), "size": service.files.total(project.id),
                         "text": service.files.read(project.id, f"notes/{text}").decode() if text else ""})


def reads(request, ref):
    """What the process of the service sees."""
    api = service.api()
    return JsonResponse({"projects": {p.id: [p.name, p.address, p.status] for p in api.projects([ref]).values()},
                         "members": [[m["subject"], m["name"], m["role"]] for m in api.members(ref)]})


@receiver.event("project.deleting")
def deleting(event):
    heard("keeper", event.type, project=event.project)
    if not (ORDERS / "stuck").exists():
        service.files.delete_project(event.project)
        service.confirm_deletion(event.project, event.id)


@receiver.event("member.removed", "member.added", "person.deleted")
def member(event):
    heard("keeper", event.type, project=event.project, subject=event.subject)


@receiver.remaining
def remaining(project):
    return int(service.files.total(project) > 0)


@receiver.periodic("count")
def count():
    heard("keeper", "count")


@receiver.check("keeper-full")
def full(now):
    return (2, "no cabe nada más") if (ORDERS / "full").exists() else (0, "")
