from __future__ import annotations

import json

from queve_service import ACT, MEMBER, Service, hooks
from queve_service.http import json_body, ok

service = Service("trial_jobs")


class Reading(hooks.JobType):
    name = "reading"

    def order(self, ctx, fields, files, estimate_only):
        source = files["file"]
        assert source.read()[:3] == b"uno"
        return ctx.api.jobs.create(self.name, title=source.name, params={"title": source.name}, inputs={"input/source": source},
                                   split={"kind": "trial.split", "resource": "cpu", "input_path": "input/source"},
                                   estimate=[{"kind": "trial.read", "resource": ctx.models.default("chat"), "units": 3}])

    def on_split(self, call):
        pieces = json.loads(call.output.read())
        return [hooks.Part("trial.read", "llm", params={"n": n},
                           input_path=call.jobs.write(call.job["id"], f"parts/piece/{n:04d}", piece)) for n, piece in enumerate(pieces)]

    def finish(self, call):
        read = [output.read().decode() for _, output in call.jobs.outputs(call.job["id"], "trial.read")]
        return hooks.Part("trial.merge", "cpu", input_path=call.jobs.write(call.job["id"], "parts/all", "\n".join(read)))

    def on_merge(self, call):
        return {"txt": call.jobs.write(call.job["id"], "result/read.txt", call.output)}

    def describe(self, call):
        return {"summary": {"pieces": len(call.jobs.parts(call.job["id"], kind="trial.read"))}} if "summary" in call.aspects else {}


class Gathering(hooks.JobType):
    name = "gathering"

    def on_part_done(self, call):
        n = call.job["state"]["left"]
        more = [hooks.Part("trial.read", "llm", input_path="input/one")] if n else None
        return hooks.JobUpdate(parts=more, state={**call.job["state"], "left": max(n - 1, 0)})

    def finish(self, call):
        done = len(call.jobs.parts(call.job["id"], done=True))
        every = len(call.jobs.parts(call.job["id"]))
        return hooks.JobUpdate(results={"txt": call.jobs.write(call.job["id"], "result/count.txt", f"{done} de {every}")})


service.receiver.job_type(Reading.name, Reading)
service.receiver.job_type(Gathering.name, Gathering)


@service.route(project="", keys=True, person=True, POST=ACT)
def gather_view(request, ctx):
    """A job held while it is prepared, as those of documents: started, or discarded."""
    body = json_body(request)
    held = ctx.api.jobs.create("gathering", title="Varias", hold=True, inputs={"input/one": b"uno"}, metadata={"left": 0})
    jobs = service.api().jobs
    if body.get("discard"):
        jobs.discard(held["id"])
        return ok({"id": held["id"]})
    parts = [{"kind": kind, "resource": body.get("resource", "llm"), "input_path": "input/one"} for kind in body["kinds"]]
    return ok(jobs.start(held["id"], parts=parts, params={"kinds": body["kinds"]}, metadata={"left": body.get("more", 0)}))


@service.route(project="", keys=True, GET=MEMBER, POST=ACT)
def file_view(request, ctx, file_id: str):
    """A file of the person, and the address with which a browser opens it alone."""
    if request.method == "POST":
        return ok({"link": ctx.api.link(request.path)})
    return ctx.files.get(file_id).response(request)
