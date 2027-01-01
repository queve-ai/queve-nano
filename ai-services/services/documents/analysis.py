"""The analysis of a document before processing it (docs/design/documents-service.md, 3.2): its pages, those without a
text layer, the fonts of mathematics and the pictures, whether it seems a scientific article, its fingerprint and the
reading it needs. With pypdfium2, in about a second; nothing leaves the portal. What cannot be read (protected with a
password, damaged, a format that is not read, too long) says why, and stays out of the batch.

A document is its bytes or, one of a batch, its path on disk: then only what is looked at is read, never whole in memory
(docs/design/software-architecture.md, 2.3)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import math
import mmap
import re
import shutil
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from django.conf import settings

from .texts import t

# The formats of a batch: those that docling reads, and Markdown and text, which are taken as they are.
DOCLING = {"pdf", "docx", "pptx", "xlsx", "html", "htm"}
DIRECT = {"md", "markdown", "txt"}
FORMATS = DOCLING | DIRECT
# Fonts that bring formulas: Computer Modern and Latin Modern, the AMS symbols, STIX, Cambria Math, XITS, Asana and
# the mathematics of TeX Gyre (with their subset prefix, ABCDEF+).
MATH_FONT = re.compile(rb"/BaseFont\s*/(?:[A-Z]{6}\+)?(?:CM(?:MI|SY|EX|BSY|MIB)\d+|LMMath|LatinModernMath|"
                       rb"STIX\w*Math|STIXGeneral|CambriaMath|Cambria-Math|MSAM\d+|MSBM\d+|XITSMath|Asana-?Math|"
                       rb"TeXGyre\w*Math)", re.I)
IMAGE = re.compile(rb"/Subtype\s*/Image\b")
# The pictures of a Word, PowerPoint or Excel file: those of its folder of media.
OFFICE_IMAGE = re.compile(r"(?:word|ppt|xl)/media/[^/]+\.(?:png|jpe?g|gif|bmp|tiff?|emf|wmf|svg|webp)", re.I)
REFERENCES = re.compile(r"^\s*(?:\d+\.?\s*)?(references|bibliography|referencias|bibliograf[ií]a|works cited)\s*$",
                        re.I | re.M)
DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+", re.I)
ARXIV = re.compile(r"\barXiv:\s?\d{4}\.\d{4,5}", re.I)
# Characters of a page of text, to count the pages of what has none (Markdown, text, HTML).
CHARS_PER_PAGE = 3000


@dataclass
class Analysis:
    name: str
    kind: str                  # its extension
    size: int
    sha256: str
    pages: int = 0
    scanned: int = 0           # pages without a text layer: read with OCR
    scanned_pages: list[int] = field(default_factory=list)   # which (the first 100)
    math: bool = False         # fonts of mathematics: formulas
    images: int = 0
    article: bool = False      # it seems a scientific article: references, DOI, arXiv
    problem: str = ""          # why it stays out, for the person

    @property
    def many_images(self) -> bool:
        """Half a picture per page or more (slides, guides with screenshots): part of what it says is only in them."""
        return bool(self.pages) and self.images / self.pages >= 0.5

    @property
    def reading(self) -> str:
        """The automatic reading: the full one when it has formulas, scanned pages or many pictures."""
        if self.kind not in ("pdf",):
            return "fast"
        return "full" if (self.math or self.scanned or self.many_images) else "fast"

    def as_dict(self) -> dict:
        return {**asdict(self), "reading": self.reading}


def extension(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


@contextlib.contextmanager
def _seen(data: bytes | Path):
    """The bytes of a document, to look for something in them: those of a path, mapped (what is not looked at is not read)."""
    if isinstance(data, bytes) or not data.stat().st_size:
        yield data if isinstance(data, bytes) else b""
        return
    with data.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as view:
        yield view


def _opened(data: bytes | Path):
    """What zipfile takes of a document."""
    return io.BytesIO(data) if isinstance(data, bytes) else data


def analyse(name: str, data: bytes | Path) -> Analysis:
    with _seen(data) as view:
        found = Analysis(name=name, kind=extension(name), size=len(view), sha256=hashlib.sha256(view).hexdigest())
    if found.kind not in FORMATS:
        found.problem = t("this format is not read (.{0}): PDF, Word, PowerPoint, Excel, HTML, Markdown or text",
                          found.kind or '?')
        return found
    try:
        if found.kind == "pdf":
            _pdf(found, data)
        elif found.kind in ("docx", "pptx", "xlsx"):
            _office(found, data)
        else:
            most = settings.JOBS_DOCUMENTS_MAX_DOC_PAGES * CHARS_PER_PAGE * 4      # a character takes up to 4 bytes
            if found.size > most:       # too long, whatever it says: it is not read
                found.pages = math.ceil(found.size / 4 / CHARS_PER_PAGE)
            else:
                text = (data if isinstance(data, bytes) else data.read_bytes()).decode("utf-8", errors="replace")
                found.pages = max(1, math.ceil(len(text) / CHARS_PER_PAGE))
                found.article = _seems_article(text)
    except _Unreadable as e:
        found.problem = str(e)
    if not found.problem and found.pages > settings.JOBS_DOCUMENTS_MAX_DOC_PAGES:
        found.problem = t("it has {0} pages, more than the {1} of each document",
                          found.pages, settings.JOBS_DOCUMENTS_MAX_DOC_PAGES)
    return found


class _Unreadable(Exception):
    pass


def _pdf(found: Analysis, data: bytes | Path) -> None:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data if isinstance(data, bytes) else str(data))
    except pdfium.PdfiumError as e:
        raise _Unreadable(t("it is protected with a password") if "password" in str(e).lower() else t("it is damaged")) from e
    try:
        found.pages = len(pdf)
        texts = []
        for i in range(found.pages):
            page = pdf[i]
            text = page.get_textpage().get_text_bounded() or ""
            if len(text.strip()) < 20:
                found.scanned += 1
                if len(found.scanned_pages) < 100:
                    found.scanned_pages.append(i + 1)
            if i < 3 or i >= found.pages - 8:       # the start and the end: the header and the references
                texts.append(text)
            page.close()
    finally:
        pdf.close()
    with _seen(data) as view:
        found.math = MATH_FONT.search(view) is not None
        found.images = sum(1 for _ in IMAGE.finditer(view))
    found.article = _seems_article("\n".join(texts))


def _office(found: Analysis, data: bytes | Path) -> None:
    """Word, PowerPoint and Excel: the pages (or slides) that the file says, and its text."""
    try:
        z = zipfile.ZipFile(_opened(data))
    except zipfile.BadZipFile as e:
        raise _Unreadable(t("it is damaged")) from e
    names = set(z.namelist())
    if "EncryptedPackage" in names or "[Content_Types].xml" not in names:
        raise _Unreadable(t("it is protected with a password or damaged"))
    app = z.read("docProps/app.xml").decode("utf-8", errors="replace") if "docProps/app.xml" in names else ""
    tag = {"docx": "Pages", "pptx": "Slides", "xlsx": "TitlesOfParts"}[found.kind]
    counted = re.search(rf"<{tag}>(\d+)</{tag}>", app)
    body = {"docx": "word/document.xml", "pptx": "", "xlsx": ""}[found.kind]
    text = re.sub(r"<[^>]+>", " ", z.read(body).decode("utf-8", errors="replace")) if body in names else ""
    if found.kind == "pptx":
        found.pages = len([n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)])
    elif counted:
        found.pages = int(counted.group(1))
    else:
        found.pages = max(1, math.ceil(len(text) / CHARS_PER_PAGE))
    found.pages = max(found.pages, 1)
    found.images = len([n for n in names if OFFICE_IMAGE.fullmatch(n)])
    found.article = _seems_article(text)


def _seems_article(text: str) -> bool:
    """A scientific article: a final section of references, and DOI or arXiv."""
    signals = bool(REFERENCES.search(text)) + bool(DOI.search(text)) + bool(ARXIV.search(text))
    return signals >= 2 or bool(REFERENCES.search(text)) and len(re.findall(r"\[\d+\]", text)) >= 5


def expand(name: str, data: Path, folder: Path) -> list[tuple[str, Path]]:
    """The files of an upload: a ZIP brings its documents (without folders of macOS nor hidden files), each one written in
    `folder`; the rest is itself."""
    if extension(name) != "zip":
        return [(name, data)]
    try:
        z = zipfile.ZipFile(data)
    except zipfile.BadZipFile:
        return [(name, data)]                   # its analysis says that it cannot be read
    out = []
    total = 0
    with z:
        for info in z.infolist():
            base = info.filename.rsplit("/", 1)[-1]
            if info.is_dir() or info.filename.startswith("__MACOSX") or base.startswith("."):
                continue
            total += info.file_size
            if total > settings.FILE_MAX_BYTES or len(out) >= settings.JOBS_DOCUMENTS_MAX_FILES * 2:
                break
            target = folder / f"{data.name}-{len(out)}"         # never by the name that it brings
            with z.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            out.append((base, target))
    return out
