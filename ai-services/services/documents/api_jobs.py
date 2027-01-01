"""The batches of the AI service «Documents» in its own API (docs/design/documents-service.md, 4): /api/queve/v1/batches/
estimate, /api/queve/v1/batches/<id>/documents and /api/queve/v1/batches/<id>/documents/<n>/result, routes of a member
of the SDK (service.route(keys=True)): with the key of API of a member, as the API of the jobs,
which creates the batches, says how they go and gives their ZIP; or with the token of context of the person (the page of
«My documents»), or a link signed for them. Only the batches of who calls; read by the interface of the Distribution
(governance.jobs)."""

from __future__ import annotations

from django.utils.datastructures import MultiValueDict
from queve_common.objects import NotFound
from queve_service import MEMBER
from .apitools import ApiError, ok

from . import governance
from .batch import hooks, result, state
from .sdk import service
from .texts import t

# The types of content of what a document of a batch gives, by the extension of its file.
CONTENT_TYPES = {"md": "text/markdown; charset=utf-8", "json": "application/json",
                 "bib": "application/x-bibtex; charset=utf-8", "pdf": "application/pdf",
                 "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                 "tex": "application/x-tex; charset=utf-8"}


@service.route(project="", keys=True, POST=MEMBER)
def batch_estimate(request, ctx):
    """POST batches/estimate: what a batch would be, without ordering it (the analysis of each file, its options, its
    cost and its room in «My documents»), with the fields and the files of POST /jobs of the type «documents». The
    estimate of POST /jobs with `estimate_only` is that of queve (its parts, priced)."""
    token = governance.current.set(ctx)
    try:
        params = {k: request.POST.get(k) for k in request.POST if k not in ("type", "estimate_only")}
        params.pop("file_id", None)
        files = MultiValueDict({"file": ctx.files.given(request)}) if request.POST.get("file_id") else request.FILES
        found = hooks.Documents().estimate(governance.caller_of(ctx), params, files)
    except governance.JobRefused as e:
        raise ApiError(e.status, e.message, e.code) from None
    finally:
        governance.current.reset(token)
    return ok(found)


def own_batch(ctx, job_id: str):
    token = governance.current.set(ctx)
    try:
        return result.own_batch(governance.caller_of(ctx), job_id)
    finally:
        governance.current.reset(token)


@service.route(project="", keys=True, GET=MEMBER)
def batch_documents(request, ctx, job_id: str):
    """Each document of a batch: its state, its quality, its doubts, why it failed, what it is about and its
    identifier in «My documents»."""
    job = own_batch(ctx, job_id)
    if job is None:
        raise ApiError(404, t("The batch {0} does not exist.", job_id), "not_found")
    return ok({"object": "list", "data": [result.public_document(r) for r in result.table(job)]})


DOCUMENT_FORMATS = {"md": "{folder}.md", "json": "{folder}.json", "summary": "resumen.md", "card": "ficha.md",
                    "bib": "referencias.bib", "docx": "{folder}.docx", "tex": "{folder}.tex"}


@service.route(project="", keys=True, GET=MEMBER)
def batch_document_result(request, ctx, job_id: str, n: int):
    """One document of a batch, while the batch goes on or once it ends: its Markdown, its JSON, its summary, its
    card, its references (BibTeX), its Word, its LaTeX or its original."""
    job = own_batch(ctx, job_id)
    if job is None or job.status == "expired":
        raise ApiError(404, t("The batch {0} does not exist.", job_id), "not_found")
    row = next((r for r in result.table(job) if r["n"] == n), None)
    if row is None or not row["folder"]:
        raise ApiError(404, t("That document does not exist or is not converted yet."), "not_found")
    fmt = request.GET.get("format") or "md"
    base = f"{state.result_dir(job)}/documentos/{row['folder']}"
    if fmt == "original":
        name = state.original_name(row["folder"], state.rows_of(job)[n]["kind"])
    elif fmt in DOCUMENT_FORMATS:
        name = DOCUMENT_FORMATS[fmt].format(folder=row["folder"])
    else:
        raise ApiError(400, t("Formats: {0}.", ', '.join([*DOCUMENT_FORMATS, 'original'])), "invalid_format")
    content_type = CONTENT_TYPES.get(name.rsplit(".", 1)[-1], "application/octet-stream")
    try:
        return governance.jobs().file(job, f"{base}/{name}").response(request, content_type=content_type, filename=name)
    except NotFound:
        raise ApiError(404, t("This document has no «{0}».", fmt), "not_found") from None
