"""Each document of a batch, from its conversion to its folder: its figures, its doubts, what the AI does with it, and «My
documents»."""

from __future__ import annotations

import io
import json
import zipfile

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from queve_common.jobs import PartSpec

from .. import access, db, governance, ingest, processor, prompts, storage, textproc
from ..models import Document, DocumentVersion
from ..texts import t
from .references import apply_bibliography, ask_doi, references_part, references_ready
from .state import FORMATS, folder_of, name_in_job, of_team, original_name, read_file, result_dir, rows_of, state_of, write_file

PAGE_BREAK = textproc.PAGE_BREAK


def join_stretches(outputs: list[dict]) -> dict:
    """The conversion of a long PDF from those of its stretches, in order: the Markdown with a page break between
    them, and the elements renumbered so that their references are still unique."""
    if len(outputs) == 1:
        return outputs[0]
    joined = {"markdown": PAGE_BREAK.join(o.get("markdown") or "" for o in outputs),
              "errors": [e for o in outputs for e in o.get("errors") or []], "converter": "docling"}
    pages, items, offsets = {}, [], {}
    layout_pages, layout_items = {}, []
    for o in outputs:
        found = o.get("elements") or {}
        pages.update(found.get("pages") or {})
        counts: dict[str, int] = {}
        for item in found.get("items") or []:
            group, index = item["ref"].rsplit("-", 1)
            counts[group] = max(counts.get(group, 0), int(index) + 1)
            items.append({**item, "ref": f"{group}-{int(index) + offsets.get(group, 0)}"})
        for group, count in counts.items():
            offsets[group] = offsets.get(group, 0) + count
        layout = o.get("layout") or {}
        layout_pages.update(layout.get("pages") or {})
        layout_items += layout.get("items") or []
    joined["elements"] = {"pages": pages, "items": items}
    if layout_items:
        joined["layout"] = {"pages": layout_pages, "items": layout_items}
    return joined


def converted(job, n: int, data: dict) -> list[PartSpec]:
    """A document converted: its figures out of the Markdown, what is doubtful, its folder in the batch and, with
    «Keep», its document in «My documents»; then what the AI does with it (the parts that follow)."""
    row, opts, state = rows_of(job)[n], job.params["options"], state_of(job, n)
    raw = data.get("markdown") or ""
    title = processor.title_of(textproc.normalise(processor.DATA_IMAGE.sub("", raw)), row["name"].rsplit(".", 1)[0])
    folder = folder_of(n, title)
    base = f"{result_dir(job)}/documentos/{folder}"
    with_figures, figures = processor.take_figures(raw, lambda name, b: write_file(job, f"{base}/{name}", b))
    md = textproc.normalise(with_figures)
    if not md.strip():
        state.update(status="failed", error=t("The conversion came out empty."), folder=folder, title=title)
        return []
    errors = list(dict.fromkeys([*(data.get("errors") or []), *([data["fallback"]] if data.get("fallback") else [])]))
    doubts = processor.doubts(md, scanned_pages=row.get("scanned_pages"), elements=data.get("elements"), errors=errors)
    if data.get("converter") and data["converter"] not in ("docling", "direct"):
        state["reader"] = data["converter"]      # the engine of the OCR service that read it
    if data.get("fallback"):
        state["reading"] = "fast"            # what it was read with in the end
    write_file(job, f"{base}/{folder}.md", processor.annotate(md, doubts))
    specs = formats_part(job, n, md, doubts, base)
    write_file(job, f"{base}/{folder}.json", json.dumps({
        "file": row["name"], "sha256": row["sha256"], "pages": row["pages"], "reading": row["reading"],
        "converter": data.get("converter", "docling"), "title": title, "doubts": doubts, "figures": figures,
        "elements": data.get("elements") or {}}, ensure_ascii=False, indent=1))
    if opts["originals"] and row.get("input"):
        write_file(job, f"{base}/{original_name(folder, row['kind'])}", governance.jobs().file(job, name_in_job(row["input"])))
    state.update(status="converted", folder=folder, title=title, doubts=len(doubts),
                 quality=processor.quality(doubts, row["pages"]), figures=len(figures))
    if opts["keep"]:
        keep(job, row, state, data, with_figures, figures, doubts, base, title)
    if opts["summary"] or opts["card"]:
        specs.append(PartSpec(kind="documents.ai", resource=settings.JOBS_DOCUMENTS_AI_MODEL, input=md,
                              units=len(md), params={"n": n, **prompts.ai_params(
                                  opts["summary"], opts["card"], settings.JOBS_DOCUMENTS_AI_MAX_CHARS)}))
    else:
        state["status"] = "done"
    return specs + references_ready(job, n)


def formats_part(job, n: int, md: str, doubts: list[dict], base: str) -> list[PartSpec]:
    """The Word and the LaTeX of a document, if they were asked: a part of the slot `cpu` with pandoc, which gets
    its Markdown with the doubts as comments of Word, and its figures."""
    formats = job.params["options"].get("formats") or []
    if not formats:
        return []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("document.md", processor.annotate(md, doubts, "word"))
        for name in governance.jobs().files(job, f"{base}/figuras"):
            if "/" not in name[len(f"{base}/figuras/"):]:
                z.writestr(f"figuras/{name.rsplit('/', 1)[-1]}", read_file(job, name))
    return [PartSpec(kind="documents.formats", resource="cpu", input=buffer.getvalue(), units=len(md),
                     params={"n": n, "formats": formats})]


def formats_done(job, n: int, output: bytes) -> None:
    state = state_of(job, n)
    base = f"{result_dir(job)}/documentos/{state['folder']}"
    with zipfile.ZipFile(io.BytesIO(output)) as z:
        for fmt in FORMATS:
            if f"document.{fmt}" in z.namelist():
                write_file(job, f"{base}/{state['folder']}.{fmt}", z.read(f"document.{fmt}"))
    state["formats"] = True


def keep(job, row: dict, state: dict, data: dict, md: str, figures: list[dict], doubts: list[dict], base: str,
         title: str) -> None:
    """The document in «My documents», or in those of the team: its original, its conversion with its figures, published without an index;
    if it does not fit there, only in the ZIP, and the table says why."""
    person, project = governance.person_and_project(job)
    collection = None
    if project is not None and person is not None:
        # What was ordered for the team is of the team, whatever its person is now.
        collection = access.team_collection(project) if of_team(job) else access.my_documents(person, project)
    if collection is None:
        state["keep_error"] = (t("The documents of the team are not available.") if of_team(job) else
                               t("«My documents» is not available."))
        return
    try:
        ingest.check_file(row["name"], row.get("size") or 0)       # before it is read whole
        original = read_file(job, row["input"])
        with db.atomic():
            replaced = collection.documents.filter(pk=row.get("replaces")).first() if row.get("replaces") else None
            if replaced is not None:                # repeated: a new version of the same document
                document = replaced
                version = ingest.add_version(person, document, ContentFile(original, name=row["name"]), convert=False)
                Document.objects.filter(pk=document.pk).update(batch=job.id)
            else:
                document = ingest.create_document(person, collection, ContentFile(original, name=row["name"]),
                                                  title=title, convert=False)
                Document.objects.filter(pk=document.pk).update(batch=job.id, folder=job.metadata.get("batch", "")[:120])
                version = document.versions.get()
            assets = ""
            if figures:
                assets = f"{storage.version_dir(version)}/assets"
                for figure in figures:
                    storage.write(f"{assets}/{figure['file']}", read_file(job, f"{base}/{figure['file']}"))
            DocumentVersion.objects.filter(pk=version.pk).update(doubts=doubts, page_range=(
                {"first": row["page_range"][0], "last": row["page_range"][1], "total": row["pages_total"]}
                if row.get("page_range") else None))
            ingest.start_render(person, version.pk)
            ingest.conversion_done(version, {
                "markdown": md, "converter": "direct" if row["reading"] == "direct" else "docling",
                "errors": data.get("errors") or [], "layout": data.get("layout"), "elements": data.get("elements"),
                "assets": assets}, quiet=True)
    except ingest.IngestError as e:
        state["keep_error"] = e.message
        return
    state["my_document"], state["my_version"] = document.pk, version.pk


def reuse(job, row: dict) -> list[PartSpec]:
    """A document already in «My documents»: its folder from there, without converting it again nor charging it;
    only what the AI has not done with it yet (the parts that follow)."""
    opts, state = job.params["options"], state_of(job, row["n"])
    document = Document.objects.filter(pk=row["my_document"]).select_related("current_version").first()
    version = document.current_version if document is not None else None
    if version is None:
        state.update(status="failed", error=t("It is no longer in the documents of the team.") if of_team(job) else
                     t("It is no longer in «My documents»."))
        return []
    document.touch()
    folder = folder_of(row["n"], document.title)
    base = f"{result_dir(job)}/documentos/{folder}"
    md = version.text
    write_file(job, f"{base}/{folder}.md", processor.annotate(md, version.doubts or []))
    elements_path = f"{storage.version_dir(version)}/elements.json"
    elements = json.loads(storage.read_bytes(elements_path)) if storage.exists(elements_path) else {}
    write_file(job, f"{base}/{folder}.json", json.dumps({
        "file": version.original_name, "sha256": version.original_sha256, "pages": version.pages,
        "converter": version.converter, "title": document.title, "doubts": version.doubts, "elements": elements},
        ensure_ascii=False, indent=1))
    for name in storage.files_below(version.assets_dir) if version.assets_dir else []:
        write_file(job, f"{base}/{name}", storage.read_bytes(f"{version.assets_dir}/{name}"))
    if opts["originals"] and version.original_path:
        write_file(job, f"{base}/{original_name(folder, version.extension)}", storage.read_bytes(version.original_path))
    specs = formats_part(job, row["n"], md, version.doubts or [], base)
    state.update(status="converted", folder=folder, title=document.title, doubts=len(version.doubts or []),
                 quality=processor.quality(version.doubts or [], version.pages), reused=True,
                 my_document=document.pk, my_version=version.pk)
    if opts.get("references") and version.bibliography:
        apply_bibliography(job, row["n"], version.bibliography, keep_version=False)
        state["references_done"] = True
        if opts.get("doi", "none") != "none":
            specs += ask_doi(job, row["n"])
    elif opts.get("references") and version.extension == "pdf" and version.original_path:
        copy = write_file(job, f"input/{row['n']}.pdf", storage.read_bytes(version.original_path))
        specs.append(references_part(row["n"], copy, version.pages))
    done_ai = {} if opts.get("redo_ai") else (version.ai or {})
    summary, card = opts["summary"] and not done_ai.get("summary"), opts["card"] and not done_ai.get("card")
    if version.ai:
        write_ai(job, row["n"], version.ai, state, base, folder)
    if summary or card:
        specs.append(PartSpec(kind="documents.ai", resource=settings.JOBS_DOCUMENTS_AI_MODEL, input=md,
                              units=len(md), params={"n": row["n"], **prompts.ai_params(
                                  summary, card, settings.JOBS_DOCUMENTS_AI_MAX_CHARS)}))
    else:
        state["status"] = "done"
    return specs


def write_ai(job, n: int, result: dict, state: dict, base: str, folder: str) -> None:
    """The summary and the card of a document, in its folder."""
    title = state.get("title") or folder
    if result.get("summary"):
        write_file(job, f"{base}/resumen.md", f"# Resumen: {title}\n\n{result['summary'].strip()}\n")
        state["summary"] = processor.first_sentence(result["summary"])
    if result.get("card"):
        lines = [f"# Ficha de lectura: {title}", "", "| Campo | Valor | Página |", "|---|---|---|"]
        for key, label in prompts.CARD_FIELDS:
            value = result["card"].get(key) or {}
            if not isinstance(value, dict):
                value = {"valor": str(value)}
            text = str(value.get("valor") or "No consta").replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {label} | {text} | {value.get('pagina') or ''} |")
        write_file(job, f"{base}/ficha.md", "\n".join(lines) + "\n")
        state["card"] = result["card"]


def summarised(job, n: int, result: dict) -> None:
    """What the AI did with a document: in its folder and, if it is in «My documents», with its version."""
    state = state_of(job, n)
    folder = state.get("folder") or folder_of(n, "documento")
    base = f"{result_dir(job)}/documentos/{folder}"
    if result.get("summary") and state.get("doubts"):
        result["summary"] = (result["summary"].strip() + f"\n\n*El documento tiene {state['doubts']} dudas de "
                             "lectura: compruébalas antes de fiarte del resumen.*")
    write_ai(job, n, result, state, base, folder)
    if result.get("card_error"):
        state["card_error"] = result["card_error"]
    if state.get("my_version"):
        version = DocumentVersion.objects.filter(pk=state["my_version"]).first()
        if version is not None:
            ai = {**(version.ai or {}), "model": settings.JOBS_DOCUMENTS_AI_MODEL, "prompts": prompts.VERSION,
                  "at": timezone.now().isoformat(), "batch": job.id}
            ai.update({k: result[k] for k in ("summary", "card") if result.get(k)})
            version.ai = ai
            version.save(update_fields=["ai"])       # encrypted as it is saved (a sealed column)
    state["status"] = "done"
