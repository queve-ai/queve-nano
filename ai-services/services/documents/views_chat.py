"""The window of the chat (docs/design/chat-processor.md): what the script of the portal inside LibreChat asks, with the
token of context of the person in the project of the chat (which it asks with the session of the portal), when a document (PDF, Word, PowerPoint, Excel or HTML) is attached. Its configuration (whether
the project offers it, the context of each model, the token of Django), the analysis of each document before choosing
(what it has, how many tokens each page takes, what it costs, whether it was already read), the full reading as a
batch of one document of «Documents» (now or when there is room), and its text ready for the conversation: cut where
it fits, with its notices for the model.

The rules are those of the batches (documents/batch/) and of «My documents» (access.my_documents). What it needs of
the Governance and the Distribution (the member, the quota, the prices, the queue and the batches) comes from their
interface in the SDK, through documents/governance.py (docs/design/software-architecture.md, 2.11)."""

from __future__ import annotations

import io
import re
import zipfile
from decimal import Decimal

import pypdfium2 as pdfium
from django.conf import settings
from django.http import Http404, JsonResponse
from django.utils import timezone
from queve_service import features

from . import access, analysis, governance, locate, processor, textproc
from .batch import order, result
from .governance import JobRefused
from .sdk import service
from .texts import day, decimals, t

CHARS_PER_TOKEN = 3.5
FIGURE_LINK = re.compile(r"!\[([^\]]*)\]\((figuras/[^)\s]+)\)")


def _error(status: int, message: str, code: str = "") -> JsonResponse:
    return JsonResponse({"error": {"message": message, "code": code}}, status=status)


class Member:
    """Who opens the window: the person (of the context of the request) and their project."""

    def __init__(self, user, project):
        self.user, self.project = user, project


def window(*methods: str):
    """A route of the window: the token of context of the person, an active member of the open project of the address
    (404 otherwise, as before), and the context of the request for what it asks queve."""
    def wrap(view):
        @service.route(project="project")
        def inner(request, ctx, project: str, **kwargs):
            if request.method not in methods:
                return _error(405, t("Method not allowed."), "method_not_allowed")
            if ctx.via != "context" or ctx.person is None or ctx.project is None or ctx.role is None \
                    or governance.membership_status(ctx) != "active" or ctx.project.status != "active":
                raise Http404
            token = governance.current.set(ctx)
            try:
                return view(request, Member(governance.person_of(ctx), ctx.project),
                            project, **kwargs)
            finally:
                governance.current.reset(token)
        inner.__name__ = view.__name__
        return inner
    return wrap


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def summary(job) -> dict:
    """A batch of one document (a job of the SDK), as the window follows it: its state, its progress and its cost."""
    api = job.api or {}
    percent = (api.get("progress") or {}).get("percent")
    if percent is None:
        percent = int(job.parts_done * 100 / job.parts_total) if job.parts_total else 0
    return {"id": job.id, "title": job.title, "status": job.status, "status_label": api.get("status_label", job.status),
            "created_at": _iso(job.created_at), "finished_at": _iso(job.finished_at),
            "estimated_end": _iso(job.estimated_end), "expires_at": _iso(job.expires_at), "percent": percent,
            "estimated_cost": float(job.estimated_cost or 0), "cost": float(job.cost or 0),
            "folder": job.metadata.get("batch", ""), "documents": result.counts(job),
            "zip": job.status == "completed" and "zip" in job.results, "active": not job.is_final
            and job.status != "cancelling", "page": job.url,
            "followup_of": job.params.get("options", {}).get("followup_of"), "followup": job.metadata.get("followup")}


def _enabled(m) -> bool:
    return features.enabled("chat_processor") and governance.offers(m.project, governance.DOCUMENTS)


@window("GET")
def chat_config(request, m: Member, project: str):
    """Whether the window is on in this project, and what the script needs to estimate what fits. Always, the models
    of the service and those that see images: the script holds an image for a model that does not see it. With the
    window, the names of the texts of «My documents» as the window gives them (<documento>.md): a citation of one
    of them opens its viewer (chat_cite)."""
    models = {"models": sorted(settings.CHAT_PROCESSOR_CONTEXTS), "vision": sorted(settings.CHAT_PROCESSOR_VISION)}
    if not _enabled(m):
        return JsonResponse({"enabled": False, **models})
    mine = access.my_documents(m.user, m.project, create=False)
    texts = [f"{slug}.md" for slug in mine.documents.filter(current_version__isnull=False).values_list("slug", flat=True)] \
        if mine is not None else []
    return JsonResponse({"enabled": True, **models, "base": f"/p/{project}/documents/",
                         "contexts": settings.CHAT_PROCESSOR_CONTEXTS, "reserve": settings.CHAT_PROCESSOR_ANSWER_RESERVE,
                         "chars_per_token": CHARS_PER_TOKEN, "now_minutes": settings.CHAT_PROCESSOR_NOW_MINUTES,
                         "documents": texts, "priced": service.platform.has("prices@1"),
                         "notices": service.platform.has("notices@1"), "references": settings.JOBS_DOCUMENTS_REFERENCES})


def _text_of(data: bytes, kind: str) -> str:
    """The text of a Word, PowerPoint, Excel or HTML file, without its marks, to estimate what it takes."""
    if kind in ("docx", "pptx", "xlsx"):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return ""
        parts = [n for n in z.namelist() if re.fullmatch(r"word/document\.xml|ppt/slides/slide\d+\.xml|ppt/notesSlides/"
                                                         r"notesSlide\d+\.xml|xl/sharedStrings\.xml", n)]
        raw = " ".join(z.read(n).decode("utf-8", errors="replace") for n in parts)
    else:
        raw = data.decode("utf-8", errors="replace")
    return " ".join(re.sub(r"<[^>]+>", " ", raw).split())


def page_tokens(data: bytes, found: analysis.Analysis) -> list[int]:
    """How many tokens each page will take once read: its text layer (more, with formulas in LaTeX), or the average of
    a scanned page. Of what is not a PDF, its text spread over its pages (or slides)."""
    if found.kind != "pdf":
        return [int(len(_text_of(data, found.kind)) / CHARS_PER_TOKEN / found.pages)] * found.pages
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError:
        return []
    factor = settings.CHAT_PROCESSOR_LATEX_FACTOR if found.math else 1.0
    out = []
    for page in pdf:
        chars = len(page.get_textpage().get_text_range().strip())
        out.append(int(chars / CHARS_PER_TOKEN * factor) if chars > 100 else settings.CHAT_PROCESSOR_SCANNED_PAGE_TOKENS)
    return out


def _known_json(project: str, document) -> dict:
    version = document.current_version
    return {"id": document.pk, "title": document.title, "date": day(timezone.localtime(version.published_at or version.created_at)),
            "reviewed": bool(version.corrected_at), "page_range": version.page_range,
            "review": f"/p/{project}/documents/manage/docs/{document.slug}/v/{version.number}/review"}


def recommended(found: analysis.Analysis) -> str:
    """The reading that the window recommends: that of the batches for a PDF (the full one with formulas, scanned pages
    or many figures); for the rest, the full one if it has figures, which only it describes."""
    if found.kind == "pdf":
        return found.reading
    return "full" if found.images else "fast"


@window("POST")
def chat_analyze(request, m: Member, project: str):
    """POST p/<project>/documents/chat/analyze: each document (`file`: PDF, Word, PowerPoint, Excel or HTML), with what
    the window shows before choosing."""
    if not _enabled(m):
        raise Http404
    mine = access.my_documents(m.user, m.project, create=False)
    known = order.known_documents(mine)
    waiting = governance.jobs().waiting(("ocr", "docling"))
    full, figure = ("documents", "full_page", 1), ("documents", "figure", 1)
    per_page = {"now": float(governance.cost(full, deferred=False)), "queue": float(governance.cost(full))}
    per_figure = {"now": float(governance.cost(figure, deferred=False)), "queue": float(governance.cost(figure))}
    out = []
    for upload in request.FILES.getlist("file"):
        data = upload.read()
        found = analysis.analyse(upload.name, data)
        document = known.get(found.sha256)
        row = {"name": upload.name, **found.as_dict(), "recommended": recommended(found),
               "tokens": page_tokens(data, found) if not found.problem else [],
               "known": _known_json(project, document) if document is not None else None,
               "seconds": round(found.pages * settings.CHAT_PROCESSOR_SECONDS_PER_PAGE + waiting * 30)}
        out.append(row)
    full_now = Decimal(str(round(sum(r["pages"] * per_page["now"] + r["images"] * per_figure["now"]
                                     for r in out if not r["problem"]), 6)))
    # What is left to the person this week, for «4 % of what you have left» (null: no limit), and whether reading them
    # now fits in it.
    quota = governance.quota(m.project, m.user)
    left = quota.remaining
    message = quota.refusal or ("" if left is None or full_now <= left else
                                t("Reading them now would cost {0} credits, and you have {1} left.",
                                  decimals(full_now.quantize(Decimal("0.01"))), decimals(left.quantize(Decimal("0.01")))))
    return JsonResponse({"documents": out, "per_page": per_page, "per_figure": per_figure,
                         "quota": {"fits": not message, "message": message,
                                   "remaining": float(left) if left is not None else None}})


@window("POST")
def chat_process(request, m: Member, project: str):
    """POST p/<project>/documents/chat/process: the full reading of a document (`file`) as a batch of one document, now
    (at the interactive price, before the queue) or when there is room; with `pages`, only that stretch of a PDF (the
    rest is read whole)."""
    if not _enabled(m):
        raise Http404
    upload = request.FILES.get("file")
    if upload is None:
        return _error(400, t("The document is missing."), "missing_file")
    now = request.POST.get("now", "true") in ("1", "true", "yes", "on")
    pages = request.POST.get("pages", "") if analysis.extension(upload.name) == "pdf" else ""
    params = {"reading": "full", "figures": "describe", "summary": "false", "card": "false", "originals": "false",
              "keep": "true", "references": request.POST.get("references", "false"),
              "doi": request.POST.get("doi", "none") or "none", "pages": pages,
              "now": "true" if now else "false", "origin": "chat"}
    try:
        job = order.create(governance.caller(m.project, m.user), [(upload.name, upload)], params)
    except JobRefused as e:
        return _error(e.status, e.message, e.code)
    return JsonResponse(summary(job), status=201)


# -- The text for the conversation ------------------------------------------------------------------------------------

def _clean_cut(md: str, limit: int) -> int:
    """Where to cut the Markdown before `limit` characters: at the end of a section or of a paragraph, never inside a
    formula, a table or a block of code."""
    if len(md) <= limit:
        return len(md)

    def whole(position: int) -> bool:
        before = md[:position]
        return before.count("$$") % 2 == 0 and before.count("```") % 2 == 0

    # The end of a section if it is near the limit (the last quarter); if not, the end of a paragraph. A blank line is
    # never inside a table.
    sections = [m.start() for m in re.finditer(r"\n(?=#{1,6} )", md[:limit]) if m.start() >= limit * 0.75]
    paragraphs = [m.start() for m in re.finditer(r"\n\n", md[:limit])]
    for position in [*reversed(sections), *reversed(paragraphs)]:
        if whole(position):
            return position
    return max(limit, 0)


def _assets(document):
    """The images of the text of a document of «My documents», by the API, with a link signed for the person of the
    context (the script asks them without its header)."""
    from urllib.parse import quote

    ctx = governance.current.get()
    path = f"/api/queve/v1/collections/{document.collection.slug}/documents/{document.pk}/assets"
    signed = ctx.api.link(path) if ctx is not None and ctx.person is not None else path
    joiner = "&" if "?" in signed else "?"
    return lambda src: f"{signed}{joiner}name={quote(src, safe='/')}"


def chat_markdown(document, version, budget: int, images: bool, project: str) -> dict:
    """The text of a version for the conversation (docs/design/chat-processor.md, 4): its figures as their
    descriptions (and, if they go too, the name of their image), what is doubtful marked, and cut where it fits, with
    a note at the beginning and where it is cut so that the model does not answer as if it had read everything."""
    md = processor.annotate(version.text, version.doubts or [])
    figures = []
    assets = _assets(document)

    def figure(match: re.Match) -> str:
        name = match.group(2).rsplit("/", 1)[-1]
        figures.append({"name": name, "url": assets(match.group(2))})
        return f"[{match.group(1) or 'Figura'}" + (f": la imagen va adjunta, {name}]" if images else "]")

    md = FIGURE_LINK.sub(figure, md)
    marks = {m.start(): int(m.group(1)) for m in textproc.PAGE_MARK.finditer(md)}
    pages = version.page_range or {"first": 1, "last": version.pages or len(marks) or 1, "total": version.pages or 1}
    offset = pages["first"] - 1
    cut, until = None, pages["last"]
    if budget and len(md) / CHARS_PER_TOKEN > budget:
        position = _clean_cut(md, int(budget * CHARS_PER_TOKEN))
        heading = [h for h in re.findall(r"^#{1,6} (.+)$", md[:position], re.M)][-1:] or [""]
        if marks:
            read = [page for start, page in marks.items() if start < position]
            until = (max(read) if read else 1) + offset
            missing = f"Faltan las páginas {until + 1} a {pages['total']}."
        else:                                   # a Word or an HTML page: the text has no pages
            until, missing = None, "Falta el resto del documento."
        md = md[:position].rstrip() + f"\n\n[Documento cortado por falta de espacio. {missing}]\n"
        cut = {"until": until, "total": pages["total"], "section": heading[0]}
    if until is None:
        partial = "; parcial: falta el final"
    elif until < pages["total"] or pages["first"] > 1:
        partial = f"; parcial: páginas {pages['first']} a {until} de {pages['total']}"
    else:
        partial = ""
    note = f"*{document.title}* (texto leído con la lectura completa{partial})."
    return {"markdown": f"{note}\n\n{md}", "name": f"{document.slug}.md", "title": document.title,
            "figures": figures if images else [], "figures_total": len(figures), "cut": cut,
            "doubts": len(version.doubts or []), "quality": processor.quality(version.doubts or [], version.pages or 1)}


@window("GET")
def chat_document(request, m: Member, project: str, doc_id: int):
    """GET p/<project>/documents/chat/docs/<id>?budget=<tokens>&images=1: the text of a document of «My documents»
    for the conversation (read now, or already read)."""
    if not _enabled(m):
        raise Http404
    mine = access.my_documents(m.user, m.project, create=False)
    document = mine.documents.filter(pk=doc_id, current_version__isnull=False).select_related(
        "current_version").first() if mine is not None else None
    if document is None:
        raise Http404
    try:
        budget = max(int(request.GET.get("budget") or 0), 0)
    except ValueError:
        budget = 0
    document.touch()
    return JsonResponse(chat_markdown(document, document.current_version, budget,
                                      request.GET.get("images") in ("1", "true"), project))


@window("GET")
def chat_batch(request, m: Member, project: str, job_id: str):
    """GET p/<project>/documents/chat/batches/<id>: the state of the reading of a PDF from the chat, and its document
    in «My documents» when it is ready."""
    job = result.own_batch(governance.caller(m.project, m.user), job_id)
    if job is None:
        raise Http404
    rows = result.table(job)
    row = rows[0] if rows else {}
    review = ""
    if row.get("my_document"):
        mine = access.my_documents(m.user, m.project, create=False)
        document = mine.documents.filter(pk=row["my_document"]).select_related("current_version").first() if mine else None
        if document is not None and document.current_version is not None:
            review = _known_json(project, document)["review"]
    return JsonResponse({**summary(job), "document": row.get("my_document"), "status_document": row.get("status"),
                         "review": review, "reason": row.get("reason") or row.get("keep_error") or ""})


@window("POST")
def chat_cite(request, m: Member, project: str):
    """POST p/<project>/documents/chat/cite: where a citation of the file search of the chat points
    (docs/design/chat-processor.md, 6.2). `name`, the text of a document of «My documents» as the window gave it
    (<documento>.md), and `text`, the cited fragment: the address of its viewer at the element where the fragment
    starts, or at the start if it is not found."""
    if not _enabled(m):
        raise Http404
    name = request.POST.get("name", "")
    mine = access.my_documents(m.user, m.project, create=False)
    document = mine.documents.filter(slug=name[:-3], current_version__isnull=False).select_related(
        "current_version").first() if mine is not None and name.endswith(".md") else None
    if document is None:
        raise Http404
    ref = locate.cited_element(document.current_version, request.POST.get("text", ""))
    document.touch()
    return JsonResponse({"url": f"/p/{project}/documents/docs/{document.slug}" + (f"?el={ref}" if ref else ""),
                         "element": ref, "title": document.title})
