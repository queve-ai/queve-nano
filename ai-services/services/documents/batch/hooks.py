"""The type of job «Documents», which queve calls (receiver.py): it orders its batch, leads it as its parts end and delivers it."""

from __future__ import annotations

import json
import logging
from decimal import ROUND_HALF_UP, Decimal

from queve_common.jobs import PartSpec
from queve_service import QueveError

from .. import governance, ingest
from ..governance import JobRefused
from ..kinds import Bridge
from ..texts import day, t
from .document import converted, formats_done, join_stretches, summarised
from .order import again, create, flag, ids_of, remaining_of
from .references import doi_done, references_ready, start_followup
from .result import counts, own_batch, reason_of, table, write_zip, zip_name
from .state import JobError, of_team, part_output, read_file, result_dir, state_of

log = logging.getLogger("documents.batch")


def _api_credits(value) -> str | None:
    """Credits for the API: a string with two decimals ("50.00"), as every API of queve."""
    return None if value is None else f"{Decimal(str(value)).quantize(Decimal('0.01'), ROUND_HALF_UP):f}"


def _uploads(files) -> list:
    """The files of a request (those named `file`, several), or of a dict (the order of a service: file, file2…)."""
    if hasattr(files, "getlist"):
        return files.getlist("file")
    return [f for name, f in sorted((files or {}).items()) if name.startswith("file")]


class Documents(Bridge):
    """The type «Documents» ([[job_type]] with `hooks = true` in the manifest, which says its label, its parts that
    go to the internet and that a document that fails does not stop the batch): it leads its batch itself."""

    def order(self, ctx, fields: dict, files, estimate_only: bool):
        """A batch by the API of the jobs (POST /api/queve/v1/jobs with its type), for the person of the context:
        create, as the process orders it for them. A refusal, QueveError."""
        caller = governance.caller_of(ctx)
        params = {**fields, **({"estimate_only": True} if estimate_only else {})}
        try:
            found = self.create(caller, params, files)
        except JobRefused as e:
            raise QueveError(e.status, e.message, e.code) from None
        if isinstance(found, dict):
            return found.get("parts") or []
        return {"id": found.id}

    def estimate(self, caller, params: dict, files) -> dict:
        """The analysis of a batch before ordering it, with its cost and its room (the route batches/estimate)."""
        found = self.create(caller, {**params, "estimate_only": True}, files)
        found.pop("parts", None)
        return found

    def create(self, caller, params: dict, files):
        """A batch by the API of the jobs: from its files or, again, from documents of «My documents» (`documents`)
        or of another batch (`batch`: those of it still there, with its options), with the corrections, repeated, or
        what the AI does; with estimate_only, only its estimate. To the person of a token of context (the page of «My
        documents»), the estimate says too what is left to them this week (`remaining`)."""
        estimate_only = flag(params, "estimate_only", False)
        if params.get("documents") or params.get("batch"):
            ids = ids_of(params.get("documents"))
            options = {k: v for k, v in params.items() if k not in ("documents", "mode", "type", "estimate_only", "batch")}
            if params.get("batch"):
                source = own_batch(caller, str(params["batch"]))
                if source is None:
                    raise JobError(t("The batch {0} does not exist.", params['batch']), "not_found", 404)
                options = {**source.params.get("options", {}), **options}
                ids = ids or [r["my_document"] for r in table(source) if r["my_document"]]
            result = again(caller, ids, options, str(params.get("mode") or "rebuild"), estimate_only=estimate_only)
        else:
            uploads = [f if isinstance(f, tuple) else (f.name or "documento", f) for f in _uploads(files)]
            result = create(caller, uploads, params, estimate_only=estimate_only)
        if isinstance(result, dict):
            extra = {} if caller.api else {"remaining": remaining_of(caller)}
            return {**result, "estimated_cost": _api_credits(result["estimated_cost"]),
                    "estimated_cost_now": _api_credits(result["estimated_cost_now"]), **extra}
        return result

    def summary(self, job) -> dict:
        """How many documents, ended, with doubts and failed, its folder in «My documents», the batch of the DOI
        that follows it or that it follows, and whether what it converts is of the team."""
        return {"documents": counts(job), "team": of_team(job), "folder": job.metadata.get("batch", ""), "followup": job.metadata.get("followup"),
                "followup_of": job.params.get("options", {}).get("followup_of")}

    def partial(self, job):
        """A ZIP with what has ended (docs/design/documents-service.md, 4)."""
        return write_zip(job, f"{result_dir(job)}/parcial.zip"), f"{job.id}-parcial.zip"

    def part_done(self, job, part) -> list[PartSpec]:
        n = part.params.get("n")
        if part.kind == "documents.pages":
            state = state_of(job, n)
            done = state.setdefault("stretches", {})
            done[str(part.params.get("stretch", 0))] = part.output
            if len(done) < int(part.params.get("stretches", 1)):
                return []
            outputs = [json.loads(read_file(job, done[str(i)])) for i in range(len(done))]
            state.pop("stretches", None)
            return converted(job, n, join_stretches(outputs))
        if part.kind == "documents.ai":
            summarised(job, n, json.loads(part_output(job, part) or b"{}"))
        elif part.kind == "documents.references":
            state_of(job, n)["references_path"] = part.output
            return references_ready(job, n)
        elif part.kind == "documents.doi":
            doi_done(job, n, part, json.loads(part_output(job, part) or b"{}"))
        elif part.kind == "documents.formats":
            formats_done(job, n, part_output(job, part))
        return []

    def lead(self, job) -> None:
        """Every part has ended: what failed is said, and the ZIP is made."""
        for part in self.jobs.parts(job):
            if part.status != "failed":
                continue
            state = state_of(job, part.params.get("n"))
            if part.kind == "documents.pages":
                state.update(status="failed", error=reason_of(part.error))
            elif part.kind == "documents.references":
                state["references_error"] = ingest.reason_of(part.error, t("its references could not be taken out"))
            elif part.kind == "documents.doi":
                state["doi_error"] = t("its DOI could not be searched")
            elif part.kind == "documents.formats":
                state["formats_error"] = t("its Word or its LaTeX could not be made")
            elif state.get("status") == "converted":
                state["ai_error"] = t("the AI could not deal with it: {0}", ingest.reason_of(part.error, t("the model did not answer")))
        job.results = {"zip": write_zip(job, f"{result_dir(job)}/{zip_name(job)}")}
        # A batch that timed out (JOBS_MAX_DAYS) delivers what was done, without starting the one of its DOI.
        if job.params["options"].get("doi") == "all" and not job.params["options"].get("followup_of") \
                and not job.timed_out:
            try:
                followup = start_followup(job)
            except Exception:              # the batch is delivered all the same; its DOI can be asked again
                log.exception("the batch of the DOI of the references of %s could not start", job.id)
                followup = None
            if followup is not None:
                job.metadata["followup"] = followup.id
        return None

    def notice(self, job) -> str:
        rows = table(job)
        if job.params["options"].get("followup_of"):
            found = sum(state_of(job, r["n"]).get("doi", 0) for r in rows)
            return (t("The DOI of the references are ready: {0} found in {1} document. Download «{2}».", found, len(rows), job.title)
                    if len(rows) == 1 else
                    t("The DOI of the references are ready: {0} found in {1} documents. Download «{2}».", found, len(rows), job.title))[:300]
        done = [r for r in rows if r["status"] in ("done", "converted")]
        fresh = [r for r in done if not r["reused"]]
        failed = [r for r in rows if r["status"] in ("failed", "skipped")]
        parts = [t("«{0}» has ended: {1} converted and summarised", job.title, len(fresh)) if job.params["options"]["summary"] else
                 t("«{0}» has ended: {1} converted", job.title, len(fresh))]
        doubtful = sum(1 for r in fresh if r["doubts"])
        if doubtful:
            parts[0] += t(", {0} of them with doubts", doubtful)
        if len(done) > len(fresh):
            parts.append(t("{0} were already converted", len(done) - len(fresh)))
        if failed:
            reason = failed[0]["reason"]
            parts.append((t("{0} could not be read", len(failed)) if len(failed) == 1 else t("{0} of them could not be read", len(failed)))
                         + (f" ({reason})" if len(failed) == 1 and reason else ""))
        expires = t(" The ZIP can be downloaded until {0}.", day(job.expires_at)) if job.expires_at else ""
        return ("; ".join(parts) + "." + expires)[:300]
