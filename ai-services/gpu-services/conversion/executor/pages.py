"""The pages of a PDF that docling does not read well: the scanned ones, which a model that sees images transcribes, and those whose letters
docling does not decode, which it reads again in another way.

Measured with 24 lines and 24 formulas that people wrote by hand (IAM and MathWriting), as the characters that are wrong: the OCR of docling,
28 % of the text, and almost none of the formulas is right; a model that sees images (Qwen 35B), 1 % and 12 %."""

from __future__ import annotations

import concurrent.futures as cf
import re
from pathlib import Path

import httpx
from queve_common.documents import PAGE_BREAK
from queve_common.texts import texts_of

from .figures import IMAGE

t = texts_of(__file__)

PROMPT = ("Transcribe esta página en Markdown, tal como está escrita: en su idioma, con todo su texto y sin corregir, resumir ni añadir nada. "
          "Los títulos, con #; las listas y las tablas, en Markdown; las fórmulas, en LaTeX entre signos $. Une las líneas que son del mismo "
          "párrafo. Si una palabra no se lee, escribe [ilegible]. Si la página está en blanco, escribe solo [en blanco]. Devuelve solo la "
          "transcripción.")
BLANK = "[en blanco]"
TOKENS = 4000                   # at most, for each page
AT_ONCE = 4                     # pages in flight
WORDS = 20                      # a page with fewer does not say whether docling decodes its letters
FENCE = re.compile(r"\A```(?:markdown|md)?\n(?P<text>.*?)\n?```\Z", re.S)


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{4,}", text.lower()))


def undecoded(path: Path, md: str, stretch: tuple[int, int] | None = None) -> bool:
    """Whether docling has not understood the letters of a PDF that have no name, as those of TeX in images (Type 3): most of the words that
    the PDF itself says, in its first pages or in those of a stretch, are not in its text. Of a scanned PDF, which says none, no."""
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError:
        return False
    try:
        there: set[str] = set()
        first, last = stretch or (1, len(pdf))
        for n in range(first - 1, min(last, len(pdf), first + 19)):
            page = pdf[n]
            there |= words(page.get_textpage().get_text_bounded() or "")
            page.close()
    finally:
        pdf.close()
    return len(there) >= WORDS and len(there & words(md)) < len(there) / 2


def numbered(md: str, document: dict) -> dict[int, str] | None:
    """The Markdown of each page; None if it is not known whose each piece is: docling leaves no mark for some empty pages."""
    chunks = md.split(PAGE_BREAK)
    every = sorted(int(page.get("page_no", key)) for key, page in (document.get("pages") or {}).items())
    full = sorted({int(prov["page_no"]) for group in ("texts", "tables", "pictures") for item in document.get(group) or []
                   if (item.get("content_layer") or "body") == "body" for prov in (item.get("prov") or [])[:1] if prov.get("page_no")})
    for pages in (every, full):
        if len(pages) == len(chunks):
            return {**dict.fromkeys(every, ""), **dict(zip(pages, chunks))}
    return None


def transcribe(ctx, endpoint: tuple[str, dict], uri: str) -> str | None:
    """A page, as the model reads it; None if it could not, or if it did not finish (it may be repeating itself)."""
    url, headers = endpoint
    try:
        r = ctx.models.post(url, timeout=300, headers=headers, json={
            "model": ctx.params["pages_model"], "max_tokens": TOKENS, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": uri}}, {"type": "text", "text": PROMPT}]}]})
        r.raise_for_status()
        choice = r.json()["choices"][0]
        text = (choice["message"].get("content") or "").strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return None
    if not text or choice.get("finish_reason") == "length":
        return None
    fenced = FENCE.match(text)
    text = fenced["text"].strip() if fenced else text
    return "" if text == BLANK else text


def read(ctx, endpoint: tuple[str, dict] | None, md: str, document: dict, errors: list[str]) -> tuple[str, dict[int, str]]:
    """The Markdown with its scanned pages (`scanned_pages`, in the params of the part) as the model of the part (`pages_model`) reads them,
    and those pages. One that it cannot read stays as docling read it, and the conversion says so."""
    images = {int(page.get("page_no", key)): str((page.get("image") or {}).get("uri") or "") for key, page in (document.get("pages") or {}).items()}
    wanted = [n for n in sorted(images) if n in set(ctx.params.get("scanned_pages") or ())]
    if not wanted:
        return md, {}
    found: dict[int, str] = {}
    if endpoint is not None:
        with cf.ThreadPoolExecutor(AT_ONCE) as pool:
            texts = pool.map(lambda n: transcribe(ctx, endpoint, images[n]) if images[n].startswith("data:image") else None, wanted)
            found = {n: text for n, text in zip(wanted, texts) if text is not None}
    chunks = numbered(md, document)
    if chunks is None:
        if len(found) < len(images):        # the others would be lost
            found = {}
        chunks = dict.fromkeys(images, "")
    for n in wanted:
        if n not in found:
            errors.append(t("The page {0} is scanned, and the model that reads them could not: it is as the OCR read it, which fails more.", n))
    if not found:
        return md, {}
    keep = ctx.params.get("figures") in ("extract", "describe")
    for n, text in found.items():
        pictures = [match[0] for match in IMAGE.finditer(chunks[n])] if keep else []
        chunks[n] = "\n\n" + "\n\n".join([text, *pictures]) + "\n\n"
    return PAGE_BREAK.join(chunks[n] for n in sorted(chunks)), found


def replaced(result: dict, found: dict[int, str]) -> None:
    """Where the texts are, with each page that the model has read as only one: it does not say where each line is."""
    for name, items in (("layout", (result.get("layout") or {}).get("items")), ("elements", (result.get("elements") or {}).get("items"))):
        if items is None:
            continue
        sizes = result[name]["pages"]
        where = (lambda item: item[1]) if name == "layout" else (lambda item: item.get("page"))
        last = max([int(item["ref"].rsplit("-", 1)[1]) for item in items if name == "elements" and item["ref"].startswith("texts-")], default=-1)
        rest = [item for item in items if where(item) not in found]
        for n, text in sorted(found.items()):
            if not text:
                continue
            box, last = [0, 0, *sizes.get(str(n), [0, 0])], last + 1
            one = [text, n, *box] if name == "layout" else {"ref": f"texts-{last}", "label": "text", "text": text, "page": n, "box": box}
            at = next((i for i, item in enumerate(rest) if (where(item) or 0) > n), len(rest))
            rest.insert(at, one)
        result[name]["items"] = rest
