"""What a batch gives: the row of each document, the files of the root of the ZIP and the ZIP."""

from __future__ import annotations

import csv
import html
import io
import json
import shutil
import tempfile
import zipfile

from django.conf import settings
from django.utils import timezone

from .. import access, bibliography, governance, ingest, prompts
from ..governance import FINAL
from ..texts import t
from .state import TYPE, has_file, of_team, original_name, read_file, result_dir, rows_of, state_of, write_file

STATUS_TEXT = {"done": "terminado", "converted": "convertido, sin lo de la IA", "failed": "ha fallado",
               "skipped": "no se ha leído", "duplicate": "repetido", "queued": "en cola", "not_done": "sin hacer"}


def table(job) -> list[dict]:
    """A row for each file of the batch, with its state now."""
    out = []
    for n, row in sorted(rows_of(job).items()):
        state = dict(job.metadata.get("documents", {}).get(str(n), {}))
        status = state.get("status") or (row["status"] if row["status"] in ("skipped", "duplicate") else "queued")
        if status == "queued" and (job.status in FINAL or job.timed_out):       # nobody will do it
            status = "not_done"
        out.append({"n": n, "file": row["name"], "folder": state.get("folder", ""), "title": state.get("title", ""),
                    "pages": row["pages"], "reading": state.get("reading") or row["reading"],
                    "quality": state.get("quality", ""),
                    "doubts": state.get("doubts", 0), "status": status,
                    "about": state.get("summary", ""), "reason": state.get("error") or row.get("problem", "")
                    or (t("the same as no. {0}", row['same_as']) if row.get("same_as") else ""),
                    "reused": bool(state.get("reused")), "my_document": state.get("my_document"),
                    "keep_error": state.get("keep_error", ""), "card": state.get("card"),
                    "header": state.get("header") or {}, "references": state.get("references"),
                    "notes": "; ".join(state[k] for k in ("references_error", "doi_error", "formats_error", "ai_error")
                                       if state.get(k))})
    return out


def counts(job) -> dict:
    """How many documents, ended, with doubts and failed. Converted and without what the AI does is ended only once
    the batch has ended (its summary failed)."""
    rows, ended = table(job), job.status in FINAL
    return {"total": len(rows), "done": sum(r["status"] == "done" or (ended and r["status"] == "converted") for r in rows),
            "doubtful": sum(bool(r["doubts"]) for r in rows),
            "failed": sum(r["status"] in ("failed", "skipped") for r in rows)}


def public_document(row: dict) -> dict:
    """A row of the table for the API: without the card (it is in the result of the document)."""
    return {"n": row["n"], "file": row["file"], "title": row["title"], "status": row["status"], "pages": row["pages"],
            "reading": row["reading"], "quality": row["quality"] or None, "doubts": row["doubts"],
            "about": row["about"] or None, "reason": row["reason"] or row["keep_error"] or None,
            "reused": row["reused"], "my_document": row["my_document"]}


def _csv(rows: list[list]) -> str:
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue()


def root_files(job, rows: list[dict]) -> dict[str, str]:
    """The files of the root of the ZIP: the table, the summaries, the cards, the report and the LEEME; in the batch
    of the DOI of the references, only the bibliographies, completed."""
    opts = job.params["options"]
    if opts.get("followup_of"):
        source = governance.jobs().get(opts["followup_of"])
        found = sum(state_of(job, r["n"]).get("doi", 0) for r in rows)
        files = bibliographies(job, rows)
        files["LEEME.md"] = (f"# {job.title}\n\nLas referencias de «{source.title if source else opts['followup_of']}», "
                             f"con los DOI que se han encontrado en Crossref y OpenAlex ({found}): `referencias.bib` y "
                             "`.ris`, `referencias-citadas.csv`, `documentos.bib` y `.ris` y, en cada carpeta, las "
                             "referencias de su documento. Sustituyen a las del ZIP de aquel lote.\n")
        return files
    files = {"documentos.csv": _csv(
        [["n", "fichero", "carpeta", "título", "autores", "año", "revista", "DOI", "páginas", "lectura", "calidad",
          "dudas", "referencias", "estado", "de qué trata", "motivo", "avisos", "en Mis documentos"]]
        + [[r["n"], r["file"], r["folder"], r["title"], r["header"].get("authors", ""), r["header"].get("year", ""),
            r["header"].get("container", ""), r["header"].get("doi", ""), r["pages"], r["reading"], r["quality"],
            r["doubts"], "" if r["references"] is None else r["references"], STATUS_TEXT.get(r["status"], r["status"]),
            r["about"], r["reason"] or r["keep_error"], r["notes"], "sí" if r["my_document"] else "no"] for r in rows])}
    files.update(bibliographies(job, rows))
    summaries = ["# Resúmenes", ""]
    for r in rows:
        path = f"{result_dir(job)}/documentos/{r['folder']}/resumen.md"
        if r["folder"] and has_file(job, path):
            text = read_file(job, path).decode("utf-8").split("\n", 2)[-1].strip()
            summaries += [f"## {r['title'] or r['file']}", "", f"*{r['file']}*", "", text, ""]
    files["resumenes.md"] = "\n".join(summaries) + "\n"
    if opts["card"]:
        header = ["fichero", "título"]
        for _, label in prompts.CARD_FIELDS:
            header += [label, f"{label}: página"]
        lines = [header]
        for r in rows:
            if not r["card"]:
                continue
            line = [r["file"], r["title"]]
            for key, _ in prompts.CARD_FIELDS:
                value = r["card"].get(key) or {}
                value = value if isinstance(value, dict) else {"valor": str(value)}
                line += [value.get("valor") or "No consta", value.get("pagina") or ""]
            lines.append(line)
        files["fichas.csv"] = _csv(lines)
    files["informe.html"] = report(job, rows)
    files["LEEME.md"] = readme(job, rows)
    return files


def bibliographies(job, rows: list[dict]) -> dict[str, str]:
    """`documentos.bib` and `.ris` (the documents, with the path of their original), and with the references,
    `referencias.bib`, `.ris` and `referencias-citadas.csv` (5)."""
    opts, kinds = job.params["options"], {n: row["kind"] for n, row in rows_of(job).items()}
    documents, cited = [], []
    for r in rows:
        if not r["folder"]:
            continue
        base = f"{result_dir(job)}/documentos/{r['folder']}"
        present = set(governance.jobs().files(job, base))
        data = json.loads(read_file(job, f"{base}/{r['folder']}.json")) if f"{base}/{r['folder']}.json" in present else {}
        header = data.get("header") or {}
        item = bibliography.document_item(header, r["title"], r["file"])
        item["folder"] = r["folder"]
        original = original_name(r["folder"], kinds.get(r["n"], ""))
        link = f"documentos/{r['folder']}/{original}" if f"{base}/{original}" in present else ""
        extra = {"abstract": header.get("abstract"), "keywords": ", ".join(header.get("keywords") or []),
                 "file": link}
        documents.append((item, {k: v for k, v in extra.items() if v}, [("L1", link)] if link else []))
        cited.append((r["folder"], data.get("references") or []))
    files = {"documentos.bib": bibliography.bibtex([(item, extra) for item, extra, _ in documents]),
             "documentos.ris": bibliography.ris([(item, ris) for item, _, ris in documents])}
    if opts.get("references"):
        merged = bibliography.merge(cited)
        note = lambda r: {"note": "Citada en el lote por: " + ", ".join(r["cited_by"])}  # noqa: E731
        files["referencias.bib"] = bibliography.bibtex([(r, note(r)) for r in merged])
        files["referencias.ris"] = bibliography.ris([(r, [("N1", note(r)["note"])]) for r in merged])
        files["referencias-citadas.csv"] = bibliography.cited_csv(merged, [item for item, _, _ in documents])
    return files


def report(job, rows: list[dict]) -> str:
    """The quality of each document, first what needs attention: what failed, and then the most doubtful."""
    e = html.escape
    failed = [r for r in rows if r["status"] in ("failed", "skipped")]
    doubtful = sorted([r for r in rows if r["doubts"]], key=lambda r: -r["doubts"])
    parts = ["<!doctype html><meta charset=utf-8><title>Informe del lote</title>"
             "<style>body{font-family:sans-serif;max-width:60rem;margin:2rem auto;line-height:1.5}"
             "td,th{border-bottom:1px solid #ddd;padding:.3rem .6rem;text-align:left}</style>",
             f"<h1>Informe: {e(job.title)}</h1>",
             f"<p>{len(rows)} ficheros; {sum(r['status'] == 'done' for r in rows)} terminados, "
             f"{len(failed)} sin leer o fallidos, {len(doubtful)} con dudas.</p>"]
    if failed:
        parts.append("<h2>No se han podido leer</h2><table><tr><th>Fichero</th><th>Motivo</th></tr>")
        parts += [f"<tr><td>{e(r['file'])}</td><td>{e(r['reason'] or 'sin motivo')}</td></tr>" for r in failed]
        parts.append("</table>")
    if doubtful:
        parts.append("<h2>Con dudas, de más a menos</h2>")
        for r in doubtful:
            path = f"{result_dir(job)}/documentos/{r['folder']}/{r['folder']}.json"
            found = json.loads(read_file(job, path)).get("doubts", []) if has_file(job, path) else []
            parts.append(f"<h3>{e(r['title'] or r['file'])} ({r['doubts']}; lectura {e(r['quality'])})</h3><ul>")
            parts += [f"<li>{'pág. ' + str(d['page']) + ': ' if d.get('page') else ''}{e(d['reason'])}</li>"
                      for d in found[:50]]
            parts.append("</ul>")
    parts.append("<h2>Todos</h2><table><tr><th>Fichero</th><th>Páginas</th><th>Lectura</th><th>Calidad</th>"
                 "<th>Dudas</th><th>Estado</th></tr>")
    parts += [f"<tr><td>{e(r['file'])}</td><td>{r['pages']}</td><td>{e(r['reading'])}</td><td>{e(r['quality'])}</td>"
              f"<td>{r['doubts']}</td><td>{e(STATUS_TEXT.get(r['status'], r['status']))}</td></tr>" for r in rows]
    parts.append("</table>")
    return "\n".join(parts)


READERS = {"paddleocr-vl": "PaddleOCR-VL", "fake": "el OCR simulado de las pruebas"}


def readers(job) -> str:
    """The engines of the OCR service that did the full reading of some document of the batch."""
    found = sorted({s["reader"] for s in job.metadata.get("documents", {}).values() if s.get("reader")})
    if not found:
        return ""
    return "; la lectura completa, con " + " y ".join(READERS.get(r, r) for r in found) + " (el servicio de OCR)"


def readme(job, rows: list[dict]) -> str:
    """How the batch was made, to cite it in a methodology: the options, the models, the instructions, the date."""
    opts = job.params["options"]
    reading = {"auto": "automática (la completa para lo que tiene fórmulas, figuras o páginas escaneadas)",
               "full": "completa para todos", "fast": "rápida para todos"}[opts["reading"]]
    lines = [f"# {job.title}", "",
             f"Hecho con {getattr(settings, 'SERVICE_DISPLAY_NAME', 'queve')}, servicio IA «Documentos», el "
             f"{timezone.localtime(job.created_at):%d/%m/%Y}.", "",
             "## Qué es cada fichero", "",
             "- `documentos.csv`: una fila por fichero: su carpeta, su título, sus páginas, la lectura, la calidad, "
             "sus dudas, su estado y de qué trata (la primera frase de su resumen).",
             "- `resumenes.md`: los resúmenes de todos, en el orden de la tabla.",
             "- `documentos.bib` y `documentos.ris`: los datos de los propios documentos (de su cabecera, si se "
             "extrajeron las referencias), con la ruta de su original, para importarlos en Zotero o JabRef.",
             *(["- `referencias.bib` y `referencias.ris`: las referencias de todo el lote, sin duplicados (el mismo "
                "DOI, o el mismo título y año), cada una con los documentos del lote que la citan.",
                "- `referencias-citadas.csv`: esas referencias por cuántos documentos del lote las citan, y si ya "
                "están en el lote."] if opts.get("references") else []),
             *(["- `fichas.csv`: una ficha de lectura por fila, cada campo con su página."] if opts["card"] else []),
             "- `informe.html`: la calidad de cada documento, sus dudas con la página, y lo que falló y por qué.",
             "- `documentos/<carpeta>/`: cada documento, con su original (si se pidió), su Markdown (las fórmulas en "
             "LaTeX y las figuras en `figuras/`), su JSON (sus elementos con sus páginas, sus dudas y, si se "
             "extrajeron, su cabecera y sus referencias), `resumen.md`, `ficha.md` y `referencias.bib`"
             + (", y su " + " y su ".join({"docx": "Word (`.docx`, con las fórmulas como ecuaciones de Word y las dudas "
                                                   "como comentarios)", "tex": "LaTeX (`.tex`)"}[f]
                                          for f in opts.get("formats") or []) if opts.get("formats") else "") + ".",
             "", "## Opciones", "",
             f"- Lectura: {reading}. La completa es la del servicio de OCR (o, sin él, docling con su etapa de "
             "fórmulas); la rápida, docling sin ella.",
             f"- Figuras: {dict(none='no', extract='extraídas', describe='extraídas y descritas por el modelo')[opts['figures']]}.",
             f"- Resumen: {'sí' if opts['summary'] else 'no'}. Ficha de lectura: {'sí' if opts['card'] else 'no'}.",
             f"- Referencias de los PDF: {'sí' if opts.get('references') else 'no'}. DOI: "
             + {"none": "no se han buscado.", "documents": "los de cada documento, en Crossref y OpenAlex.",
                "all": "los de cada documento, en Crossref y OpenAlex; los de sus referencias llegan después, en otro "
                       "lote, «… (los DOI de las referencias)», con su aviso."}[opts.get("doi", "none")],
             f"- Originales en el ZIP: {'sí' if opts['originals'] else 'no'}. Guardados en {'los documentos del equipo' if of_team(job) else '«Mis documentos»'}: "
             f"{'sí' if opts['keep'] else 'no'}.",
             "", "## Modelos e instrucciones", "",
             f"- Conversión: docling-serve{readers(job)}. Resumen y ficha: el modelo "
             f"`{settings.JOBS_DOCUMENTS_AI_MODEL}` del servicio.",
             *([f"- Cabecera y referencias: GROBID {settings.JOBS_DOCUMENTS_GROBID_VERSION}, sin consultar fuera; "
                "salen completas y correctas algo más de la mitad de las referencias: compruébalas."]
               if opts.get("references") else []),
             f"- Versión de las instrucciones: {prompts.VERSION}.", "",
             "### Resumen", "", "```text", prompts.SUMMARY, "```", "",
             *(["### Ficha de lectura", "", "```text", prompts.CARD, "```", ""] if opts["card"] else []),
             "## Lo dudoso", "",
             "Lo que puede estar mal va señalado en `informe.html`, en el JSON de cada documento y en su propio texto (en "
             "el Markdown, como comentarios `<!-- queve: duda: … -->`; en el Word, como comentarios), con su motivo y su "
             "página: páginas escaneadas o casi sin texto, fórmulas que no se pueden pintar, tablas que no cuadran, "
             "figuras sin pie y avisos del conversor. Lo que hace la IA puede equivocarse: comprueba las citas de "
             "página."]
    return "\n".join(lines) + "\n"


def write_zip(job, target: str) -> str:
    """The ZIP of the batch with what is ended now: the files of the root and the folder of each document. Made on
    disk past a size, and kept in the job by pieces."""
    rows = table(job)
    root = f"{result_dir(job)}/documentos"
    with tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024) as buffer:
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
            for name, text in root_files(job, rows).items():
                z.writestr(name, text)
            for name in governance.jobs().files(job, root):
                with z.open(f"documentos/{name[len(root) + 1:]}", "w", force_zip64=True) as dst, \
                        governance.jobs().file(job, name).open() as src:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
        return write_file(job, target, buffer)


def zip_name(job) -> str:
    return f"documentos-{job.metadata.get('date') or timezone.localdate().isoformat()}.zip"


def reason_of(error: str) -> str:
    """Why a part failed, for the person: what the worker says, without the details of the converter."""
    return ingest.reason_of(error, t("the converter could not read it"))


def own_batch(caller, job_id: str):
    """A batch of who calls (their project and their person), or None: never another person's, nor one of the team when they no
    longer manage the project."""
    job = governance.jobs().get(str(job_id)) if job_id else None
    if job is None or job.type != TYPE or (job.project, job.person) != (caller.project.id,
                                                                        governance.subject(caller.person)):
        return None
    if of_team(job) and not access.of_the_team(caller.person, caller.project):
        return None
    return job
