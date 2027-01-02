"""Ingestion (docs/design/documents.md): upload or import, conversion, review, publication.

1. A file (or a ZIP with a Markdown and its images, or a URL) becomes a new version of a
   document. Markdown and plain text are taken as they are; the other formats are converted by
   docling-serve in a deferred job ("document-convert", resource "docling") of the jobs service.
2. The lead reviews the conversion and corrects it if needed (status "review").
3. Publishing chunks the text and computes the embeddings of the fragments that changed in a
   deferred job ("document-index", parts "batch.run" on the resource "embedding"). When it ends,
   the version becomes the current one, at the same URL, and the previous one is deleted.

The cost of the ingestion goes to the deferred budget of the project of the collection, through
the membership of whoever publishes (or of a lead of the project, for the administration).
"""

from __future__ import annotations

import io
import json
import logging
import re
import zipfile
from pathlib import PurePosixPath
from urllib.parse import urldefrag, urljoin, urlparse

import httpx
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from queve_common import addresses, passes

from queve_common.jobs import PartSpec
from queve_service import QueveError

from .governance import JobRefused

from . import access, db, governance, locate, render, search, storage, textproc
from .governance import record
from .models import Chunk, Collection, Document, DocumentVersion, sha256_file
from .texts import t

log = logging.getLogger("documents.ingest")

DIRECT = {"md", "markdown", "txt", "zip"}
DOCLING = {"pdf", "docx", "pptx", "xlsx", "html", "htm"}
FORMATS = DIRECT | DOCLING
CONTENT_TYPES = {"text/html": "html", "application/xhtml+xml": "html", "application/pdf": "pdf",
                 "text/markdown": "md", "text/plain": "txt",
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
                 "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
MAX_ZIP_ENTRIES = 500
# The price of a conversion (docs/design/ocr.md, 3), which the executor of the conversion writes in the usage of its part
# with what is charged (gpu-services/conversion/executor/convert.py, priced): the full reading with the OCR service, by
# page; docling's, free, but each figure described.
PRICES = {"ocr": "documents-full", "figures": "documents-fast"}


class IngestError(Exception):
    """A document that cannot be added; the message is for the person, and the code, for the API
    (docs/design/documents.md, 11.5): unsupported_format, file_too_large, limit_reached (the space),
    invalid_status (not now) or invalid_document."""

    def __init__(self, message: str, code: str = "invalid_document"):
        super().__init__(message)
        self.message, self.code = message, code


def extension(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def check_upload(collection: Collection, name: str, size: int) -> None:
    check_file(name, size)
    check_space(collection, size)


def check_file(name: str, size: int) -> None:
    """Its format and its size."""
    ext = extension(name)
    if ext not in FORMATS:
        raise IngestError(t("Format not admitted: «.{0}». Admitted: {1}.", ext, ', '.join(sorted(FORMATS))),
                          "unsupported_format")
    if size > settings.DOCUMENTS_MAX_FILE_BYTES:
        raise IngestError(t("The file exceeds the maximum of {0} MB.", settings.DOCUMENTS_MAX_FILE_BYTES // (1024 * 1024)),
                          "file_too_large")


def check_count(collection: Collection, n: int = 1) -> None:
    """Room for `n` more documents: a notebook has at most DOCUMENTS_NOTEBOOKS_SOURCES_MAX sources (docs/design/notebooks.md)."""
    if collection.kind != Collection.Kind.NOTEBOOK:
        return
    most = settings.DOCUMENTS_NOTEBOOKS_SOURCES_MAX
    if collection.documents.count() + n > most:
        raise IngestError(t("A notebook has {0} sources at most. Remove one to add another.", most), "limit_reached")


def _named(collection: Collection) -> str:
    return t("The notebook") if collection.kind == Collection.Kind.NOTEBOOK else t("The expert")


def check_space(collection: Collection, size: int) -> None:
    """Room for `size` more bytes: in the expert, in the space of its author if it is a member's, and in
    the project. «My documents», in the room of its person (DOCUMENTS_MY_DOCUMENTS_MB) and in the project; those of the
    team, in one room as large for all of it."""
    if collection.is_processed:
        mine = settings.DOCUMENTS_MY_DOCUMENTS_MB
        if storage.collection_bytes(collection) + size > mine * 1024 * 1024:
            raise IngestError(t("«My documents» would exceed your space in this project, of {0} MB. Delete some document.", mine)
                              if collection.is_personal else
                              t("The documents of the team would exceed their space in this project, of {0} MB. Delete some document.",
                                mine), "limit_reached")
    elif storage.collection_bytes(collection) + size > settings.DOCUMENTS_MAX_COLLECTION_BYTES:
        raise IngestError(t("{0} would exceed the maximum of {1} MB. Remove some document.",
                            _named(collection), settings.DOCUMENTS_MAX_COLLECTION_BYTES // (1024 * 1024)),
                          "limit_reached")
    author = collection.author
    if collection.is_personal and author is not None and access.by_member(author, collection.project):
        mine = getattr(settings, "MEMBER_STORAGE_MB", 100)
        if access.member_bytes(author, collection.project) + size > mine * 1024 * 1024:
            raise IngestError(t("Your experts and notebooks of this project would exceed the space of each member, of {0} "
                                "MB. Remove some document.", mine), "limit_reached")
    room = collection.project.storage_mb
    if room is not None and storage.project_bytes(collection.project) + size > room * 1024 * 1024:
        raise IngestError(t("The documents of the project «{0}» would exceed its space, of {1} MB for all its experts. "
                            "Remove some document, or ask the administrators for more space.",
                            collection.project.name, room), "limit_reached")


def unique_slug(collection: Collection, title: str, exclude: int | None = None) -> str:
    base = textproc.slugify(title, 8)[:70].strip("-") or "documento"
    slug, n = base, 2
    while collection.documents.filter(slug=slug).exclude(pk=exclude).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def ingest_payer(user, collection: Collection):
    """Who orders the jobs of the ingestion, and whose deferred quota pays them (governance.caller): the person, or an
    active owner for the administration."""
    mine = governance.member(user, collection.project_id)
    payer = governance.subject(user) if mine is not None and mine.is_active else next(
        (o.person for o in governance.owners(collection.project_id) if o.is_active), "")
    if not payer:
        raise IngestError(t("The project has no active owner to pay for the conversion of its documents."))
    return governance.caller(collection.project_id, payer)


# Import from a URL (section 6.3): only public addresses, the redirects checked one by one

def _public(url: str) -> addresses.Pinned:
    """The request to a page whose every address is public (the check against SSRF that the pieces share), to one of those that
    were checked."""
    try:
        return addresses.pinned(url, addresses.check_public_url(url, schemes=("http", "https"), query=True)[0])
    except addresses.NotAllowed as e:
        raise IngestError(t("The address has to start with http:// or https://, without a user or a password.")) from e
    except addresses.Unresolved as e:
        raise IngestError(t("The server «{0}» cannot be found.", urlparse(url).hostname)) from e
    except addresses.Refused as e:
        raise IngestError(t("Only public pages of the Internet can be imported.")) from e


def fetch(url: str) -> tuple[bytes, str, str]:
    """Download a public URL: (content, extension, final URL)."""
    for _ in range(5):
        url = urldefrag(url.strip().replace(" ", "%20")).url
        to = _public(url)
        try:
            with httpx.Client(timeout=settings.DOCUMENTS_IMPORT_TIMEOUT, follow_redirects=False,
                              trust_env=False, headers={"User-Agent": "document-importer/1.0"}) as c, \
                    c.stream("GET", to.url, headers=to.headers, extensions=to.extensions) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code >= 400:
                    raise IngestError(t("The page answered with an error ({0}).", r.status_code))
                data = bytearray()
                for block in r.iter_bytes():
                    data += block
                    if len(data) > settings.DOCUMENTS_MAX_FILE_BYTES:
                        raise IngestError(t("The document of that address is too large."))
                kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
        except httpx.HTTPError as e:
            raise IngestError(t("It could not be downloaded ({0}).", type(e).__name__)) from e
        ext = CONTENT_TYPES.get(kind) or extension(urlparse(url).path)
        if ext not in FORMATS or ext == "zip":
            raise IngestError(t("That address does not give an admitted format ({0}).", kind or t("unknown")))
        return bytes(data), ext, url
    raise IngestError(t("Too many redirections."))


class Upload:
    """A file in memory with the interface of Django's uploads (chunks, name, size)."""

    def __init__(self, data: bytes, name: str):
        self.data, self.name, self.size = data, name, len(data)

    def chunks(self):
        yield self.data


# Versions

@db.atomic
def add_version(user, document: Document, upload, *, source=None, convert: bool = True) -> DocumentVersion:
    """A new version of a document from an upload (and, optionally, a source to index). `convert`: started when the
    transaction ends; without it, the caller brings the conversion (a batch of the AI service «Documents»)."""
    collection = document.collection
    check_upload(collection, upload.name, upload.size + (source.size if source else 0))
    if source is not None and extension(source.name) not in FORMATS - {"pdf"}:
        raise IngestError(t("The source to index has to be Markdown, ZIP, HTML, DOCX or text."))
    last = document.versions.order_by("-number").values_list("number", flat=True).first() or 0
    version = DocumentVersion.objects.create(document=document, number=last + 1, original_name=upload.name[:255],
                                             created_by=user.username if user is not None else "")
    base = storage.version_dir(version)
    version.original_path = f"{base}/original.{extension(upload.name)}"
    version.original_size = storage.save_upload(upload, version.original_path)
    version.original_sha256 = sha256_file(storage.open_file(version.original_path))
    if source is not None:
        version.source_name = source.name[:255]
        version.source_path = f"{base}/source.{extension(source.name)}"
        storage.save_upload(source, version.source_path)
    version.save()
    record(user, "documents.upload", f"{collection.slug}/{document.slug}", version=version.number,
           file=upload.name[:100])
    if convert:
        db.on_commit(lambda: start_conversion(user, version.pk))
    return version


def copy_to(user, source: Document, target: Collection) -> Document:
    """A document in another collection of its project, with its conversion as it is (docs/design/documents-service.md,
    6): its original, its text with the corrections of its review, its figures, its elements, its doubts and its
    references, without converting it again. There it follows the rules of that collection: in an expert, it waits
    for the review of its owner, and is indexed when it is published."""
    version = source.current_version
    if version is None or not version.text.strip():
        raise IngestError(t("«{0}» has no published conversion to copy.", source.title), "invalid_status")
    original = storage.read_bytes(version.original_path)
    base = storage.version_dir(version)
    elements, layout = f"{base}/{locate.ELEMENTS}", f"{base}/layout.json"
    with db.atomic():
        document = create_document(user, target, ContentFile(original, name=version.original_name), title=source.title,
                                   convert=False)
        copy = document.versions.get()
        assets = ""
        found = storage.files_below(version.assets_dir) if version.assets_dir else []
        if found:
            assets = f"{storage.version_dir(copy)}/assets"
            for name in found:
                storage.write(f"{assets}/{name}", storage.read_bytes(f"{version.assets_dir}/{name}"))
        DocumentVersion.objects.filter(pk=copy.pk).update(doubts=version.doubts or [], bibliography=version.bibliography or {})
        start_render(user, copy.pk)
        conversion_done(copy, {
            "markdown": version.text, "converter": version.converter or "docling",
            "elements": json.loads(storage.read_bytes(elements)) if storage.exists(elements) else None,
            "layout": json.loads(storage.read_bytes(layout)) if storage.exists(layout) else None, "assets": assets})
    record(user, "documents.copy", f"{target.slug}/{document.slug}", source=f"{source.collection.slug}/{source.slug}")
    return document


def start_render(user, version_id: int) -> None:
    """The PDF of the viewer: the original, or the office document converted (at the same time
    as the conversion of its text). The others are printed when their text is ready."""
    version = DocumentVersion.objects.select_related("document__collection").get(pk=version_id)
    if render.engine_for(version) in ("original", "libreoffice"):
        render.start(user, version)


def create_document(user, collection: Collection, upload, *, title: str = "", slug: str = "", visibility: str = "",
                    source=None, source_url: str = "", convert: bool = True) -> Document:
    title = (title or re.sub(r"[_-]+", " ", upload.name.rsplit(".", 1)[0])).strip()[:300] or t("Document")
    slug = slug or unique_slug(collection, title)
    if collection.documents.filter(slug=slug).exists():
        raise IngestError(t("There is already a document with the address «{0}» in this expert.", slug))
    check_count(collection)
    with db.atomic():
        position = (collection.documents.order_by("-position").values_list("position", flat=True).first() or 0) + 1
        document = Document.objects.create(collection=collection, slug=slug, title=title, visibility=visibility,
                                           position=position, source_url=source_url[:1000],
                                           source_fetched_at=timezone.now() if source_url else None)
        add_version(user, document, upload, source=source, convert=convert)
    return document


def create_text(user, collection: Collection, text: str, title: str) -> Document:
    """A text written or pasted by its person, as a Markdown document (the pasted sources and the notes of a notebook
    that become sources, docs/design/notebooks.md, 5). Its title goes first, as its heading, if the text has none."""
    title = title.strip()[:300] or t("Pasted text")
    body = text.replace("\r\n", "\n").strip()
    if not body.lstrip().startswith("# "):
        body = f"# {title}\n\n{body}"
    size = len(body.encode())
    check_upload(collection, "texto.md", size)
    return create_document(user, collection, Upload(body.encode(), f"{textproc.slugify(title, 8)[:60] or 'texto'}.md"),
                           title=title)


def import_url(user, collection: Collection, url: str, *, title: str = "", document: Document | None = None):
    data, ext, final = fetch(url)
    name = (PurePosixPath(urlparse(final).path).name or "pagina").rsplit(".", 1)[0] + f".{ext}"
    upload = Upload(data, name)
    if document is not None:
        Document.objects.filter(pk=document.pk).update(source_url=url[:1000], source_fetched_at=timezone.now())
        return add_version(user, document, upload).document
    return create_document(user, collection, upload, title=title or name.rsplit(".", 1)[0], source_url=url)


# Conversion

def reading_of(name: str, data: bytes, ext: str) -> tuple[str, str]:
    """How a document of an expert is read (docs/design/ocr.md, 4): a PDF with formulas, many figures or scanned
    pages, with the full reading of the OCR service, if it is on; the rest, with docling."""
    from queve_service import features

    from . import analysis

    if ext != "pdf" or not features.enabled("ocr"):
        return "docling", "fast"
    reading = analysis.analyse(name, data).reading
    return ("ocr", "full") if reading == "full" else ("docling", "fast")


def figures_model(collection) -> str:
    """Who describes the figures of the documents of an expert: its own model if it sees images, or the one of the
    service for them (DOCUMENTS_FIGURES_MODEL): the model by default of the experts only reads text."""
    seeing = getattr(settings, "CHAT_PROCESSOR_VISION", set())
    return collection.model if collection.model in seeing else settings.DOCUMENTS_FIGURES_MODEL


def describes_figures(collection, name: str, data: bytes, ext: str) -> bool:
    """Whether the conversion describes the figures (figures_model): when the expert asks for it, and
    on its own (DOCUMENTS_DESCRIBE_FIGURES_AUTO) for a PDF with many figures if there is a model that sees images, because who
    uploads some slides does not know that what is only in their figures is lost without it."""
    if collection.describe_figures:
        return True
    if ext != "pdf" or not settings.DOCUMENTS_DESCRIBE_FIGURES_AUTO:
        return False
    if figures_model(collection) not in getattr(settings, "CHAT_PROCESSOR_VISION", set()):
        return False
    from . import analysis

    return analysis.analyse(name, data).many_images


def scanned(model: str, name: str, data: bytes, ext: str) -> dict:
    """The params of the conversion for a PDF with scanned pages, if there is a model that sees images: it reads them much better than
    the OCR, above all what is written by hand (gpu-services/conversion/executor/pages.py)."""
    if ext != "pdf" or model not in getattr(settings, "CHAT_PROCESSOR_VISION", set()):
        return {}
    from . import analysis

    pages = analysis.analyse(name, data).scanned_pages
    return {"scanned_pages": pages, "pages_model": model} if pages else {}


def start_conversion(user, version_id: int) -> None:
    start_render(user, version_id)
    version = DocumentVersion.objects.select_related("document__collection").get(pk=version_id)
    path = version.source_path or version.original_path
    ext = extension(path)
    if ext in DIRECT:
        try:
            md, assets = direct_markdown(version, path)
        except IngestError as e:
            fail(version, e.message)
            return
        conversion_done(version, {"markdown": md, "converter": "direct", "assets": assets})
        return
    collection = version.document.collection
    data = storage.read_bytes(path)
    resource, reading = reading_of(version.original_name, data, ext)
    describe = describes_figures(collection, version.original_name, data, ext)
    try:
        job = governance.jobs().create(
            ingest_payer(user, collection), "document-convert",
            title=t("Conversion of «{0}»", version.document.title), params={"version": version.pk},
            parts=[PartSpec(kind="document.convert", resource=resource, input=data, units=version.original_size,
                            params={"reading": reading, "filename": f"document.{ext}",
                                    "describe_figures": describe,
                                    "figures_model": figures_model(collection) if describe else "",
                                    # Where each text is, for the fragments of a scanned PDF (locate.py), and the
                                    # elements of the conversion, to cite one of them (locate.place_elements).
                                    "layout": ext == "pdf", "elements": True, "prices": PRICES,
                                    **(scanned(figures_model(collection), version.original_name, data, ext) if resource == "docling" else {})})])
        DocumentVersion.objects.filter(pk=version.pk).update(convert_job_id=job.id,
                                                             converter="ocr" if resource == "ocr" else "docling")
    except (IngestError, JobRefused) as e:
        fail(version, e.message)


def _safe_member(name: str) -> str | None:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        return None
    return str(path)


def direct_markdown(version: DocumentVersion, path: str) -> tuple[str, str]:
    """Markdown and text are taken as they are; a ZIP brings a Markdown and its images."""
    raw = storage.read_bytes(path)
    if extension(path) != "zip":
        return _decode(raw), ""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as e:
        raise IngestError(t("The ZIP is not valid.")) from e
    entries = [i for i in z.infolist() if not i.is_dir()]
    if len(entries) > MAX_ZIP_ENTRIES or sum(i.file_size for i in entries) > settings.DOCUMENTS_MAX_FILE_BYTES * 3:
        raise IngestError(t("The ZIP has too many files or is too large once decompressed."))
    markdowns = sorted((i for i in entries if extension(i.filename) in ("md", "markdown")
                        and not i.filename.startswith("__MACOSX")), key=lambda i: (i.filename.count("/"), i.filename))
    if not markdowns:
        raise IngestError(t("The ZIP has to contain a Markdown file (.md) with the text."))
    main = markdowns[0]
    base = PurePosixPath(main.filename).parent
    assets = f"{storage.version_dir(version)}/assets"
    for i in entries:
        name = _safe_member(i.filename)
        if name is None or PurePosixPath(name).suffix.lower() not in IMAGE_TYPES:
            continue
        try:
            relative = str(PurePosixPath(name).relative_to(base)) if str(base) != "." else name
        except ValueError:
            continue
        storage.write(f"{assets}/{relative}", z.read(i))
    return _decode(z.read(main)), assets


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise IngestError(t("The text has to be in UTF-8."))


def conversion_done(version: DocumentVersion, data: dict, *, quiet: bool = False) -> None:
    """The converted Markdown: normalised, with the rules of the norms and the warnings. `quiet`: without the
    notices of each document (a batch says it once, when it ends)."""
    norms = version.document.is_norm
    md = textproc.normalise(data.get("markdown") or "", norms=norms)
    converter = data.get("converter", "docling")
    warnings = textproc.warnings(md, converter=converter, ocr=bool(data.get("ocr")))
    warnings += [t("Notice of the converter: {0}", e) for e in (data.get("errors") or [])[:5]]
    pages = len(textproc.PAGE_MARK.findall(md))
    if data.get("layout"):
        storage.write(f"{storage.version_dir(version)}/layout.json", json.dumps(data["layout"], ensure_ascii=False))
    if data.get("elements"):
        storage.write(f"{storage.version_dir(version)}/{locate.ELEMENTS}", json.dumps(data["elements"], ensure_ascii=False))
    DocumentVersion.objects.filter(pk=version.pk).update(
        markdown=md, warnings=warnings, pages=pages, converter=converter, status=DocumentVersion.Status.REVIEW,
        assets_dir=data.get("assets", "") or version.assets_dir, error="")
    version.refresh_from_db()
    if data.get("elements") and version.has_view_pdf:
        locate.place_elements(version)       # a PDF is its own PDF of the viewer: its elements, now
    if render.engine_for(version) == "chromium":
        render.start(version.author, version)
    kind = access.rules(version.document.collection)
    if kind.available and kind.auto_publish and version.text.strip():
        # Published when its conversion ends, as it is: the review is optional (docs/design/documents.md, 2.5).
        publish(version.author, version, quiet=quiet)
        return
    if quiet:
        return
    notify(version, t("The conversion of «{0}» is ready to review.", version.document.title))


# What the converter says, as its executor gives it (queve_common.executors.server): for the log, not for a person.
OF_THE_CONVERTER = re.compile(r"\w*(Permanent|Error|Exception|Timeout|Warning): |the executor answered |.*(https?://|Traceback)", re.S)


def reason_of(error: str, otherwise: str) -> str:
    """Why a part failed, for a person: what is said to be read, or else `otherwise`."""
    error = (error or "").strip()
    return error.split("\n")[0][:300] if error and not OF_THE_CONVERTER.match(error) else otherwise


def fail(version: DocumentVersion, error: str) -> None:
    DocumentVersion.objects.filter(pk=version.pk).update(status=DocumentVersion.Status.FAILED, error=error[:2000])
    version.refresh_from_db()
    notify(version, t("«{0}» could not be processed: {1}", version.document.title, error)[:300])


def notify(version: DocumentVersion, message: str) -> None:
    """A notice for the author of the version, in the bell of queve (the jobs of the library are silent)."""
    author = version.author
    if author is not None:
        governance.jobs().notify(author, message)


def _not_converted(version: DocumentVersion, job) -> None:
    log.warning("version %s was not converted: %s", version.pk, job.error if job else "its job is not there")
    fail(version, t("The conversion was cancelled.") if job and job.status == "cancelled" else reason_of(
        job.error if job else "", t("The file could not be read: it may be damaged, have a password or not be what its "
                                    "name says.")))


def sync_versions() -> int:
    """Versions whose conversion, index or render job ended without result (failed, cancelled). Their jobs, in one
    query: it is called when some pages are read, and a batch can have hundreds of versions converting."""
    rendering = list(DocumentVersion.objects.filter(view_pdf_status=DocumentVersion.ViewPdf.PENDING)
                     .exclude(render_job_id=""))
    working = list(DocumentVersion.objects.filter(status__in=[DocumentVersion.Status.CONVERTING,
                                                              DocumentVersion.Status.INDEXING]))
    job_of = {v.pk: v.convert_job_id if v.status == DocumentVersion.Status.CONVERTING else v.index_job_id
              for v in working}
    jobs = governance.jobs().many([v.render_job_id for v in rendering] + [j for j in job_of.values() if j])
    ended = ("failed", "cancelled", "expired")

    def rendered(version: DocumentVersion) -> bool:
        job = jobs.get(version.render_job_id)
        if job is not None and job.status not in ended:
            return False
        render.failed(version, (job.error if job else "") or t("The PDF could not be made."))
        return True

    def worked(version: DocumentVersion) -> bool:
        job_id = job_of[version.pk]
        if not job_id:
            return False
        job = jobs.get(job_id)
        if job is None or job.status in ended:
            if version.status == DocumentVersion.Status.INDEXING:
                Chunk.objects.filter(version=version).delete()
                DocumentVersion.objects.filter(pk=version.pk).update(status=DocumentVersion.Status.REVIEW,
                                                                     error=(job.error if job else "")[:2000])
                notify(version, t("«{0}» could not be indexed. Publish it again.", version.document.title))
            else:
                _not_converted(version, job)
            return True
        return False

    # Those of everybody, also from a page that somebody reads: one that cannot be put right is not of the others.
    return passes.each(rendering, rendered, "the PDF of the version") + passes.each(working, worked, "the version")


# Review

def save_correction(user, version: DocumentVersion, markdown: str) -> None:
    markdown = markdown.replace("\r\n", "\n")
    if markdown.strip() == version.markdown.strip():
        markdown = ""
    DocumentVersion.objects.filter(pk=version.pk).update(corrected_markdown=markdown, corrected_at=timezone.now(),
                                                         corrected_by=user.username)
    record(user, "documents.correct", f"{version.document.collection.slug}/{version.document.slug}",
           version=version.number)


# Publication: chunking and embeddings

def build_chunks(version: DocumentVersion) -> list[Chunk]:
    document = version.document
    pieces = textproc.chunk(version.text, target=settings.DOCUMENTS_CHUNK_TARGET,
                            maximum=settings.DOCUMENTS_CHUNK_MAX, norms=document.is_norm)
    chunks = []
    for seq, p in enumerate(pieces, start=1):
        text_input = search.embedding_input(document.title, p.heading_path, p.text)
        chunks.append(Chunk(version=version, document=document, collection_id=document.collection_id, seq=seq,
                            text=p.text, heading_path=p.heading_path[:1000], anchor=p.anchor[:120], page=p.page,
                            refs=p.refs, text_hash=Chunk.hash_of(text_input)))
    return chunks


def publish(user, version: DocumentVersion, *, quiet: bool = False) -> None:
    """Chunk the reviewed text; the fragments that did not change keep their vectors, and the
    rest are embedded in a deferred job. Raises IngestError if it cannot start."""
    if version.status not in (DocumentVersion.Status.REVIEW, DocumentVersion.Status.PUBLISHED):
        raise IngestError(t("This version cannot be published now."), "invalid_status")
    document = version.document
    collection = document.collection
    if not version.text.strip():
        raise IngestError(t("The conversion is empty: correct it or replace the document."), "invalid_status")
    if not access.rules(collection).indexed:
        # «My documents» is not indexed (docs/design/documents.md, 2.5): published as it is, without fragments.
        with db.atomic():
            Chunk.objects.filter(version=version).delete()
            DocumentVersion.objects.filter(pk=version.pk).update(status=DocumentVersion.Status.INDEXING, error="")
            record(user, "documents.publish", f"{collection.slug}/{document.slug}", version=version.number, fragments=0)
            render.again_on_publish(user, version)
            finalize(version.pk, quiet=quiet)
        return
    with db.atomic():
        Chunk.objects.filter(version=version).delete()
        Chunk.objects.bulk_create(build_chunks(version))
        if document.current_version_id != version.pk and search.comparable([document.current_version_id]):
            search.copy_vectors(version.pk, document.current_version_id)
        pending = list(Chunk.objects.filter(version=version, embedded=False).order_by("seq"))
        DocumentVersion.objects.filter(pk=version.pk).update(status=DocumentVersion.Status.INDEXING, error="",
                                                             embedding_model=settings.DOCUMENTS_EMBEDDING_MODEL)
        record(user, "documents.publish", f"{collection.slug}/{document.slug}", version=version.number,
               fragments=len(pending))
        render.again_on_publish(user, version)
        # Without a model of embeddings, the search is only by the words: the fragments wait for one, published.
        if not pending or not settings.DOCUMENTS_EMBEDDING_MODEL:
            db.on_commit(lambda: finalize(version.pk))
            return
        tokens = sum(len(c.text) + len(c.heading_path) for c in pending) // 3
        try:
            job = governance.jobs().create(
                ingest_payer(user, collection), "document-index", title=t("Indexing of «{0}»", document.title),
                params={"version": version.pk}, parts=index_parts(document, pending),
                cost=governance.cost((settings.DOCUMENTS_EMBEDDING_MODEL, "input", tokens)))
        except JobRefused as e:
            raise IngestError(e.message, "limit_reached") from e
        DocumentVersion.objects.filter(pk=version.pk).update(index_job_id=job.id)


def index_parts(document: Document, chunks: list[Chunk]) -> list[PartSpec]:
    """Lines of the Batch API format (the "batch.run" handler of the worker), each with several
    fragments; the ids of the fragments of each line go in the parameters of the part."""
    batch, per_part = settings.DOCUMENTS_EMBED_BATCH, settings.DOCUMENTS_EMBED_LINES_PER_PART
    lines = [chunks[i:i + batch] for i in range(0, len(chunks), batch)]
    specs = []
    for p in range(0, len(lines), per_part):
        group = lines[p:p + per_part]
        jsonl = "".join(json.dumps({
            "custom_id": f"line-{n}", "method": "POST", "url": "/v1/embeddings",
            "body": {"model": settings.DOCUMENTS_EMBEDDING_MODEL,
                     "input": [settings.DOCUMENTS_PASSAGE_PREFIX
                               + search.embedding_input(document.title, c.heading_path, c.text) for c in line]}},
            ensure_ascii=False) + "\n" for n, line in enumerate(group))
        specs.append(PartSpec(kind="batch.run", resource=settings.DOCUMENTS_EMBEDDING_MODEL, input=jsonl,
                                        units=sum(len(line) for line in group),
                                        params={"chunks": [[c.pk for c in line] for line in group]}))
    return specs


def store_index_output(part, output: bytes) -> int:
    """Vectors of a finished part of the index job."""
    groups = part.params.get("chunks") or []
    pairs = []
    for raw in output.decode().splitlines():
        if not raw.strip():
            continue
        record_ = json.loads(raw)
        n = int(str(record_.get("custom_id", "line-0")).split("-")[-1])
        if record_.get("error") or n >= len(groups):
            log.warning("embedding line %s failed: %s", n, record_.get("error"))
            said = (record_.get("error") or {}).get("message") or t("its answer is not the expected one")
            raise QueveError(502, t("The model of the search, «{0}», could not deal with the documents: {1}",
                                    part.resource, said), "embedding_failed")
        data = sorted(record_["response"]["body"]["data"], key=lambda d: d["index"])
        pairs += [(pk, d["embedding"]) for pk, d in zip(groups[n], data)]
    search.store_vectors(pairs)
    return len(pairs)


@db.atomic
def finalize(version_id: int, *, quiet: bool = False) -> None:
    """The version becomes the current one: same URL; the previous one and its files go."""
    version = DocumentVersion.objects.select_for_update().select_related("document").get(pk=version_id)
    if settings.DOCUMENTS_EMBEDDING_MODEL and Chunk.objects.filter(version=version, embedded=False).exists():
        raise ValueError("fragments without vector")
    document = Document.objects.select_for_update().get(pk=version.document_id)
    old_id = document.current_version_id
    document.current_version = version
    document.save(update_fields=["current_version"])
    DocumentVersion.objects.filter(pk=version.pk).update(status=DocumentVersion.Status.PUBLISHED,
                                                         published_at=timezone.now())
    version.refresh_from_db()
    if version.has_view_pdf:
        locate.place(version)
    for old in document.versions.exclude(pk=version.pk).exclude(status=DocumentVersion.Status.SUPERSEDED):
        if old.pk == old_id or old.status in (DocumentVersion.Status.PUBLISHED, DocumentVersion.Status.FAILED):
            retire_version(old)
    version.refresh_from_db()
    if not quiet and document.collection.kind != Collection.Kind.NOTEBOOK:
        notify(version, t("«{0}» is published (version {1}).", document.title, version.number))
    _notebook_changed(document.collection)


def _notebook_changed(collection: Collection) -> None:
    """A source of a notebook published or removed: its overview is made again (notebooks.sources_changed)."""
    if collection.kind == Collection.Kind.NOTEBOOK:
        from . import notebooks

        pk = collection.pk
        db.on_commit(lambda: notebooks.sources_changed(pk))


# What a replaced version keeps of its text, emptied (retention.py does it too with those replaced before).
SUPERSEDED_EMPTY = {"ai": {}, "doubts": [], "warnings": []}


def retire_version(version: DocumentVersion) -> None:
    """A replaced version: its fragments and files are deleted, and what it keeps of the text (the summary and the
    card of the AI, the excerpts of its doubts and warnings); the row stays as a record."""
    Chunk.objects.filter(version=version).delete()
    storage.remove(storage.version_dir(version))
    DocumentVersion.objects.filter(pk=version.pk).update(
        status=DocumentVersion.Status.SUPERSEDED, markdown="", corrected_markdown="", original_path="",
        source_path="", assets_dir="", view_pdf_path="", view_pdf_status=DocumentVersion.ViewPdf.NONE,
        **SUPERSEDED_EMPTY)


def remove_document(user, document: Document) -> None:
    """Retire a document: everything of it is deleted at once (section 11)."""
    slug = f"{document.collection.slug}/{document.slug}"
    project = document.collection.project if document.current_version_id else None
    for version in document.versions.all():
        storage.remove(storage.version_dir(version))
    collection = document.collection
    document.delete()
    record(user, "documents.remove", slug)
    if project is not None:
        _notebook_changed(collection)
