"""The references of each document of a batch: those that GROBID finds in a PDF, their DOI and the batch that follows it to look
them up (docs/design/documents-service.md, 8)."""

from __future__ import annotations

import json
from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from queve_common.jobs import PartSpec
from queve_common.objects import NotFound

from .. import bibliography, governance
from ..models import DocumentVersion, DoiLookup
from ..texts import t
from .result import table
from .state import TYPE, of_team, read_file, result_dir, rows_of, state_of, write_file


def references_part(n: int, input_path: str, pages: int) -> PartSpec:
    """The header and the references of a PDF, with GROBID, at the same time as its conversion."""
    return PartSpec(kind="documents.references", resource="grobid", input_path=input_path, units=max(pages, 1),
                    params={"n": n})


def _folder_json(job, state: dict) -> tuple[str, dict]:
    path = f"{result_dir(job)}/documentos/{state['folder']}/{state['folder']}.json"
    try:
        return path, json.loads(read_file(job, path))
    except NotFound:
        return path, {}


def references_ready(job, n: int) -> list[PartSpec]:
    """When a document is converted and GROBID has read it (whichever ends first), its references go to its folder
    and, if they were asked, its DOI are looked up (the part that follows)."""
    state = state_of(job, n)
    if not state.get("references_path") or not state.get("folder") or state.get("references_done"):
        return []
    apply_bibliography(job, n, json.loads(read_file(job, state["references_path"])))
    state["references_done"] = True
    if job.params["options"].get("doi", "none") != "none":
        return ask_doi(job, n)
    return []


def apply_bibliography(job, n: int, data: dict, *, keep_version: bool = True) -> None:
    """The header and the references of a document: in its JSON and its `referencias.bib`, a summary in the table
    and, if it is in «My documents», with its version."""
    state = state_of(job, n)
    header, references = data.get("header") or {}, data.get("references") or []
    base = f"{result_dir(job)}/documentos/{state['folder']}"
    path, document = _folder_json(job, state)
    document.update(header=header, references=references)
    write_file(job, path, json.dumps(document, ensure_ascii=False, indent=1))
    if references:
        write_file(job, f"{base}/referencias.bib", bibliography.bibtex([(r, None) for r in references]))
    state["references"] = len(references)
    state["header"] = {k: header[k] for k in ("year", "container", "doi") if header.get(k)}
    if header.get("authors"):
        state["header"]["authors"] = bibliography.authors_text(header, 3)
    if keep_version and state.get("my_version"):
        DocumentVersion.objects.filter(pk=state["my_version"]).update(bibliography={
            "header": header, "references": references, "grobid": settings.JOBS_DOCUMENTS_GROBID_VERSION,
            "at": timezone.now().isoformat(), "batch": job.id})


def _queries(document: dict, *, own: bool = True, references: bool = False) -> list[dict]:
    """What to look up of a document: its own DOI (key "h") and those of its references without one (key "r<i>")."""
    header = document.get("header") or {}
    queries = []
    if own and (header.get("doi") or header.get("title")):
        queries.append({"key": "h", "doi": bibliography.normal_doi(header.get("doi", "")), "title": header.get("title", ""),
                        "author": (header.get("authors") or [{}])[0].get("family", ""), "year": header.get("year")})
    if references:
        for i, ref in enumerate(document.get("references") or []):
            if not ref.get("doi") and ref.get("title"):
                queries.append({"key": f"r{i}", "title": ref["title"], "year": ref.get("year"),
                                "author": (ref.get("authors") or [{}])[0].get("family", "")})
    return queries


def ask_doi(job, n: int) -> list[PartSpec]:
    """The DOI of a document (in its batch) or of its references (in the batch that follows it, 8): first from the
    shared cache, and what is not there in a part of the slot `cpu`, which goes to Crossref and OpenAlex."""
    state = state_of(job, n)
    _, document = _folder_json(job, state)
    later = bool(job.params["options"].get("followup_of"))
    queries = _queries(document, own=not later, references=later)
    keys = {q["key"]: bibliography.lookup_key(q) for q in queries}
    cached = {lookup.key: lookup for lookup in DoiLookup.objects.filter(key__in=keys.values())}
    known = {k: cached[c].result for k, c in keys.items() if c in cached}
    missing = [q for q in queries if keys[q["key"]] not in cached]
    if not missing:
        doi_apply(job, n, known)
        return []
    state["doi_known"] = write_file(job, f"parts/doi-{n}-known.json", json.dumps(known, ensure_ascii=False))
    return [PartSpec(kind="documents.doi", resource="cpu", units=len(missing),
                     input=json.dumps({"queries": missing}, ensure_ascii=False),
                     params={"n": n, "mailto": settings.JOBS_DOCUMENTS_DOI_MAILTO,
                             "rate": settings.JOBS_DOCUMENTS_DOI_RATE})]


def doi_done(job, n: int, part, result: dict) -> None:
    """What Crossref and OpenAlex said: to the shared cache (also what they did not find), and to the document."""
    state = state_of(job, n)
    queries = {q["key"]: q for q in json.loads((read_file(job, part.input) if part.input else b"") or b"{}")
               .get("queries") or []}
    found = result.get("results") or {}
    now = timezone.now()
    for key, data in found.items():
        if key in queries:
            DoiLookup.objects.update_or_create(key=bibliography.lookup_key(queries[key]), defaults={
                "query": queries[key], "result": data or {}, "found": bool(data), "fetched_at": now})
    known = json.loads(read_file(job, state["doi_known"])) if state.get("doi_known") else {}
    doi_apply(job, n, {**known, **found})


def doi_apply(job, n: int, found: dict) -> None:
    state = state_of(job, n)
    path, document = _folder_json(job, state)
    header = bibliography.completed(document.get("header") or {}, found.get("h") or {})
    references = [bibliography.completed(ref, found.get(f"r{i}") or {})
                  for i, ref in enumerate(document.get("references") or [])]
    state["doi"] = sum(1 for value in found.values() if value)
    apply_bibliography(job, n, {"header": header, "references": references})
    if job.params["options"].get("followup_of"):
        state["status"] = "done"


def start_followup(source):
    """The DOI of the references of a batch, which can be thousands of slow queries, in a batch that follows it
    (8): the batch is delivered without them, and this one completes `referencias.bib` with a notice of its own,
    and the references of its documents in «My documents». Ordered by who ordered the batch, as they did (by the
    web or with their key). Nothing, if no reference lacks its DOI."""
    found = []
    for row in table(source):
        if not row["folder"]:
            continue
        _, document = _folder_json(source, {"folder": row["folder"]})
        if _queries(document, own=False, references=True):
            found.append((row, document))
    if not found:
        return None
    rows = [{"n": r["n"], "name": r["file"], "kind": rows_of(source)[r["n"]].get("kind", ""), "pages": r["pages"],
             "reading": r["reading"], "status": "reused", "problem": "", "my_document": r["my_document"]}
            for r, _ in found]
    states = {}
    for r, _ in found:
        before = state_of(source, r["n"])
        states[str(r["n"])] = {"status": "converted", "folder": r["folder"], "title": r["title"], "reused": True,
                               **{k: before[k] for k in ("my_document", "my_version", "header", "references")
                                  if k in before}}

    def prepare(job) -> list[PartSpec]:
        specs = []
        for r, document in found:
            write_file(job, f"{result_dir(job)}/documentos/{r['folder']}/{r['folder']}.json",
                   json.dumps(document, ensure_ascii=False, indent=1))
        for r, _ in found:
            specs += ask_doi(job, r["n"])
        return specs

    jobs = governance.jobs()
    return jobs.create(jobs.caller(source), TYPE, title=t("{0} (the DOI of the references)", source.title),
                       params={"options": {**source.params["options"], "followup_of": source.id}, "documents": rows,
                               "team": of_team(source)},
                       cost=Decimal("0"), metadata={**{k: source.metadata.get(k) for k in ("batch", "date")},
                                                    "documents": states}, prepare=prepare)
