"""The references of a batch of the AI service «Documents» (docs/design/documents-service.md, 5 and 9.4): what GROBID
found in each PDF (its header and its references), completed by DOI when it was asked, written as BibTeX and RIS.

- `documentos.bib` / `.ris`: the documents of the batch themselves, each with the path of its original in the ZIP
  (`file`, `L1`), so that Zotero or JabRef attach it on importing.
- `referencias.bib` / `.ris`: the references of the whole batch, without duplicates (the same DOI, or the same title
  and year once normalised), each saying which documents of the batch cite it.
- `referencias-citadas.csv`: those references by how many documents of the batch cite them, and whether they are
  already in the batch (snowballing).
- In the folder of each document, `referencias.bib`, its own.

A reference is a flat dict (gpu-services/conversion/executor/references.py): title, authors [{family, given}], year, container,
volume, issue, pages, publisher, doi, arxiv, url, raw, book, meeting.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata

# -- Normalising ------------------------------------------------------------------------------------------------------


def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()


def normal_title(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", plain(title).lower()))


def normal_doi(doi: str) -> str:
    doi = (doi or "").strip().lower()
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi)


def identity(item: dict) -> str:
    """What makes two references the same work: their DOI, or their normalised title and year."""
    doi = normal_doi(item.get("doi", ""))
    if doi:
        return f"doi:{doi}"
    title = normal_title(item.get("title", ""))
    return f"title:{title}|{item.get('year') or ''}" if title else ""


def lookup_key(query: dict) -> str:
    """The key of the shared cache of DOI (DoiLookup) for a query."""
    return hashlib.sha256(identity(query).encode()).hexdigest()


def authors_text(item: dict, limit: int = 0) -> str:
    names = [f"{a.get('family', '')}, {a.get('given', '')}".strip(", ") for a in item.get("authors") or []]
    if limit and len(names) > limit:
        return "; ".join(names[:limit]) + " et al."
    return "; ".join(names)


# -- BibTeX and RIS ---------------------------------------------------------------------------------------------------

def _bib_value(text) -> str:
    """A value of BibTeX between braces: UTF-8 as it is (biblatex, Zotero and JabRef read it), with its braces and
    backslashes neutralised."""
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text.replace("\\", "\\textbackslash{}").replace("{", "\\{").replace("}", "\\}")


def bib_type(item: dict) -> str:
    """A book; a paper of a meeting; a part of a book (GROBID says «monograph» of its container); an article; or
    something else."""
    if item.get("book"):
        return "book"
    if item.get("meeting"):
        return "inproceedings"
    if item.get("container_level") == "m" and item.get("container"):
        return "incollection"
    if item.get("container"):
        return "article"
    return "misc"


def cite_key(item: dict, used: set[str]) -> str:
    family = (item.get("authors") or [{}])[0].get("family", "")
    first = next((w for w in normal_title(item.get("title", "")).split() if len(w) > 3), "")
    base = re.sub(r"[^a-z0-9]", "", plain(family).lower()) + str(item.get("year") or "") + first
    base = base or "ref"
    key, n = base, 0
    while key in used:
        n += 1
        key = base + chr(ord("a") + n - 1) if n <= 26 else f"{base}{n}"
    used.add(key)
    return key


def bibtex_entry(item: dict, key: str, extra: dict | None = None) -> str:
    container = {"article": "journal", "inproceedings": "booktitle", "incollection": "booktitle"}.get(
        bib_type(item), "howpublished")
    fields = [("author", " and ".join(f"{a.get('family', '')}, {a.get('given', '')}".strip(", ")
                                        for a in item.get("authors") or [])),
              ("title", item.get("title")), (container, item.get("container")), ("year", item.get("year")),
              ("volume", item.get("volume")), ("number", item.get("issue")),
              ("pages", (item.get("pages") or "").replace("-", "--")), ("publisher", item.get("publisher")),
              ("doi", normal_doi(item.get("doi", ""))), ("eprint", item.get("arxiv")), ("url", item.get("url")),
              ("issn", item.get("issn"))]
    fields += list((extra or {}).items())
    body = ",\n".join(f"  {name} = {{{_bib_value(value)}}}" for name, value in fields if value not in (None, ""))
    return f"@{bib_type(item)}{{{key},\n{body}\n}}\n"


RIS_TYPES = {"article": "JOUR", "inproceedings": "CPAPER", "incollection": "CHAP", "book": "BOOK", "misc": "GEN"}


def ris_entry(item: dict, extra: list[tuple[str, str]] | None = None) -> str:
    lines = [("TY", RIS_TYPES[bib_type(item)])]
    lines += [("AU", f"{a.get('family', '')}, {a.get('given', '')}".strip(", ")) for a in item.get("authors") or []]
    pages = (item.get("pages") or "").split("-", 1)
    lines += [("TI", item.get("title")), ("T2", item.get("container")), ("PY", item.get("year")),
              ("VL", item.get("volume")), ("IS", item.get("issue")), ("SP", pages[0]),
              ("EP", pages[1] if len(pages) > 1 else ""), ("PB", item.get("publisher")),
              ("DO", normal_doi(item.get("doi", ""))), ("UR", item.get("url")), ("SN", item.get("issn"))]
    lines += extra or []
    out = [f"{tag}  - {_one_line(value)}" for tag, value in lines if value not in (None, "")]
    return "\n".join(out) + "\nER  - \n"


def _one_line(value) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()


def bibtex(items: list[tuple[dict, dict | None]]) -> str:
    used: set[str] = set()
    return "\n".join(bibtex_entry(item, cite_key(item, used), extra) for item, extra in items)


def ris(items: list[tuple[dict, list | None]]) -> str:
    return "\n".join(ris_entry(item, extra) for item, extra in items)


# -- The batch --------------------------------------------------------------------------------------------------------

def document_item(header: dict, title: str, file_name: str) -> dict:
    """The entry of a document of the batch: its header from GROBID, or at least its title and its file."""
    item = {k: v for k, v in (header or {}).items() if k not in ("abstract", "keywords", "language")}
    item.setdefault("title", title or file_name)
    return item


def merge(documents: list[tuple[str, list[dict]]]) -> list[dict]:
    """The references of every document as one list without duplicates: each, with the most complete fields found
    and `cited_by` (the folders of the documents that cite it), most cited first."""
    merged: dict[str, dict] = {}
    for folder, references in documents:
        for item in references:
            key = identity(item)
            if not key:
                continue
            found = merged.setdefault(key, {"cited_by": []})
            for name, value in item.items():
                if name in ("id", "mentions", "cited_by"):
                    continue
                if value and (not found.get(name) or (name == "authors" and len(value) > len(found[name]))):
                    found[name] = value
            if folder not in found["cited_by"]:
                found["cited_by"].append(folder)
    return sorted(merged.values(), key=lambda r: (-len(r["cited_by"]), normal_title(r.get("title", ""))))


def in_batch(item: dict, batch: list[dict]) -> str:
    """The folder of the document of the batch that is that reference, if any."""
    key = identity(item)
    for document in batch:
        if key and identity(document) == key:
            return document.get("folder", "")
    return ""


def cited_csv(merged: list[dict], batch: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["veces", "título", "autores", "año", "revista o libro", "DOI", "en el lote", "citada por"])
    for item in merged:
        writer.writerow([len(item["cited_by"]), item.get("title") or item.get("raw", ""), authors_text(item, 5),
                         item.get("year") or "", item.get("container") or "", normal_doi(item.get("doi", "")),
                         in_batch(item, batch) or "no", "; ".join(item["cited_by"])])
    return out.getvalue()


def completed(item: dict, found: dict) -> dict:
    """A reference with what Crossref or OpenAlex said of it: what it lacked, never replacing what it had."""
    if not found:
        return item
    out = dict(item)
    for name in ("doi", "container", "year", "volume", "issue", "pages", "publisher", "issn"):
        if found.get(name) and not out.get(name):
            out[name] = found[name]
    if found.get("open_access") is not None:
        out["open_access"] = found["open_access"]
        if found.get("oa_url"):
            out["oa_url"] = found["oa_url"]
    if found.get("authors") and not out.get("authors"):
        out["authors"] = found["authors"]
    return out
