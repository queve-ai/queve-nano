"""Handlers of the references of a batch of the AI service «Documentos» (docs/design/documents-service.md, 9.4):

- "documents.references" sends a PDF to GROBID (the slot "grobid" of the worker of the services VM), without
  consolidating (nothing leaves for the Internet), and returns its header and its references as JSON: the title,
  the authors, the year, the journal and the DOI of the document, and of each reference its fields, its original
  string and how many times the text cites it.
- "documents.doi" looks for the DOI and the data of some works in Crossref and OpenAlex (the slot "cpu", with
  access to the Internet): by DOI when it is known, and if not by its title, its first author and its year, taking
  only an answer whose title is the same. The portal sends only what is not in its shared cache, and keeps what
  comes back. It goes slowly on purpose: the Crossref quota is shared by the whole university.

Neither sends the key of the model servers outside: the lookups use a client of their own.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET

import httpx

from queve_common.executors import Context, Permanent, handler

TEI = {"tei": "http://www.tei-c.org/ns/1.0"}
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
CROSSREF = "https://api.crossref.org/works"
OPENALEX = "https://api.openalex.org/works"
# A title found must be this similar to the one looked for (0 to 1, on its normalised words).
SAME_TITLE = 0.9
# What GROBID answers, with a 500, of a PDF that it will never read: a broken one, and a scanned one, without text.
UNREADABLE = ("BAD_INPUT_DATA", "NO_BLOCKS")


# -- GROBID -----------------------------------------------------------------------------------------------------------

@handler("documents.references")
def documents_references(ctx: Context):
    with ctx.input.open("rb") as f:
        r = ctx.models.post(f"{ctx.slot['url'].rstrip('/')}/api/processFulltextDocument",
                            data={"consolidateHeader": "0", "consolidateCitations": "0", "includeRawCitations": "1",
                                  "segmentSentences": "0"},
                            files={"input": ("document.pdf", f, "application/pdf")})
    if r.status_code == 204:
        result = {"header": {}, "references": []}          # nothing found: not an error
    elif r.status_code in (400, 406, 415) or (r.status_code == 500 and any(why in r.text for why in UNREADABLE)):
        raise Permanent(f"GROBID could not read the PDF: {r.status_code} {r.text[:200]}")
    else:
        r.raise_for_status()
        result = parse_tei(r.text)
    out = ctx.output("references.json")
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return out, {"references": len(result["references"])}


def _text(node: ET.Element | None) -> str:
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip() if node is not None else ""


def _year(node: ET.Element | None) -> int | None:
    if node is None:
        return None
    found = re.match(r"(\d{4})", node.get("when") or _text(node) or "")
    return int(found.group(1)) if found else None


def _authors(parent: ET.Element | None) -> list[dict]:
    out = []
    for author in parent.findall("tei:author", TEI) if parent is not None else []:
        name = author.find("tei:persName", TEI)
        if name is None:
            continue
        given = " ".join(_text(f) for f in name.findall("tei:forename", TEI)).strip()
        family = _text(name.find("tei:surname", TEI))
        if family or given:
            out.append({"family": family, "given": given})
    return out


def _ids(struct: ET.Element) -> dict:
    out = {}
    for idno in struct.iter(f"{{{TEI['tei']}}}idno"):
        kind, value = (idno.get("type") or "").lower(), _text(idno)
        if kind == "doi" and value:
            out["doi"] = value.lower().removeprefix("https://doi.org/")
        elif kind == "arxiv" and value:
            out["arxiv"] = value
        elif kind in ("pmid", "pmcid", "isbn", "issn") and value:
            out[kind] = value
    return out


def bibl_struct(struct: ET.Element) -> dict:
    """A <biblStruct> of TEI as a flat reference: title, authors, year, container, volume, issue, pages,
    publisher, identifiers, address and its original string."""
    analytic, monogr = struct.find("tei:analytic", TEI), struct.find("tei:monogr", TEI)
    item: dict = {}
    title = _text(analytic.find("tei:title", TEI)) if analytic is not None else ""
    container = ""
    if monogr is not None:
        for level in ("j", "m", "s"):
            found = monogr.find(f"tei:title[@level='{level}']", TEI)
            if found is not None and _text(found):
                container, item["container_level"] = _text(found), level
                break
        meeting = monogr.find("tei:meeting", TEI)
        if meeting is not None:
            item["meeting"] = True
    if not title and container and item.get("container_level") == "m":
        title, container = container, ""                    # a book: its title is that of the monograph
        item["book"] = True
    item["title"] = title
    if container:
        item["container"] = container
    item["authors"] = _authors(analytic) or _authors(monogr)
    imprint = monogr.find("tei:imprint", TEI) if monogr is not None else None
    if imprint is not None:
        item["year"] = _year(imprint.find("tei:date", TEI))
        for scope in imprint.findall("tei:biblScope", TEI):
            unit = scope.get("unit")
            if unit in ("volume", "issue"):
                item[unit] = _text(scope) or scope.get("from") or ""
            elif unit == "page":
                first, last = scope.get("from"), scope.get("to")
                item["pages"] = f"{first}-{last}" if first and last else (first or _text(scope))
        publisher = _text(imprint.find("tei:publisher", TEI))
        if publisher:
            item["publisher"] = publisher
    item.update(_ids(struct))
    url = struct.find(".//tei:ptr[@target]", TEI)
    if url is not None:
        item["url"] = url.get("target")
    raw = struct.find("tei:note[@type='raw_reference']", TEI)
    if raw is not None:
        item["raw"] = _text(raw)
    return {k: v for k, v in item.items() if v not in (None, "", [])}


def parse_tei(text: str) -> dict:
    """The TEI of GROBID: {"header": {title, authors, year, container, doi, abstract, language, keywords},
    "references": [{id, title, authors, year, container, ..., raw, mentions}]}."""
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as e:
        raise Permanent(f"GROBID answered something that is not TEI: {e}") from e
    header_node = root.find("tei:teiHeader", TEI)
    header: dict = {}
    if header_node is not None:
        source = header_node.find(".//tei:sourceDesc/tei:biblStruct", TEI)
        if source is not None:
            header = bibl_struct(source)
        title = _text(header_node.find(".//tei:titleStmt/tei:title", TEI))
        if title:
            header["title"] = title
        if not header.get("year"):
            header["year"] = _year(header_node.find(".//tei:publicationStmt/tei:date", TEI))
        abstract = _text(header_node.find(".//tei:profileDesc/tei:abstract", TEI))
        if abstract:
            header["abstract"] = abstract
        keywords = [_text(t) for t in header_node.findall(".//tei:keywords/tei:term", TEI) if _text(t)]
        if keywords:
            header["keywords"] = keywords
    language = root.find("tei:text", TEI)
    if language is not None and language.get(XML_LANG):
        header["language"] = language.get(XML_LANG)
    elif header_node is not None and header_node.get(XML_LANG):
        header["language"] = header_node.get(XML_LANG)
    header.pop("raw", None)
    mentions: dict[str, int] = {}
    body = root.find(".//tei:text/tei:body", TEI)
    for ref in body.iter(f"{{{TEI['tei']}}}ref") if body is not None else []:
        if ref.get("type") == "bibr" and (ref.get("target") or "").startswith("#"):
            mentions[ref.get("target")[1:]] = mentions.get(ref.get("target")[1:], 0) + 1
    references = []
    for struct in root.findall(".//tei:text/tei:back//tei:listBibl/tei:biblStruct", TEI):
        item = bibl_struct(struct)
        ident = struct.get(XML_ID) or ""
        if ident:
            item["id"] = ident
            item["mentions"] = mentions.get(ident, 0)
        if item.get("title") or item.get("raw"):
            references.append(item)
    return {"header": {k: v for k, v in header.items() if v not in (None, "", [])}, "references": references}


# -- DOI --------------------------------------------------------------------------------------------------------------

def words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plain)


def similar(a: str, b: str) -> float:
    """How alike two titles are, from 0 to 1, by their words (Dice coefficient)."""
    x, y = words(a), words(b)
    if not x or not y:
        return 0.0
    common = sum(min(x.count(w), y.count(w)) for w in set(x))
    return 2 * common / (len(x) + len(y))


def _crossref_item(item: dict) -> dict:
    issued = ((item.get("issued") or {}).get("date-parts") or [[None]])[0][0]
    return {"doi": (item.get("DOI") or "").lower(), "title": " ".join(item.get("title") or []),
            "container": " ".join(item.get("container-title") or []), "year": issued,
            "issn": (item.get("ISSN") or [None])[0], "volume": item.get("volume"), "issue": item.get("issue"),
            "pages": item.get("page"), "publisher": item.get("publisher"), "type": item.get("type"),
            "authors": [{"family": a.get("family", ""), "given": a.get("given", "")} for a in item.get("author") or []],
            "source": "crossref"}


def _openalex_item(work: dict) -> dict:
    source = ((work.get("primary_location") or {}).get("source") or {})
    oa = work.get("open_access") or {}
    return {"doi": (work.get("doi") or "").lower().removeprefix("https://doi.org/"), "title": work.get("title") or "",
            "container": source.get("display_name"), "issn": source.get("issn_l"),
            "year": work.get("publication_year"), "open_access": bool(oa.get("is_oa")), "oa_url": oa.get("oa_url"),
            "source": "openalex"}


def lookup_client(mailto: str) -> httpx.Client:
    """A client of its own, without the key of the model servers; with the mailto of the service, if it has one,
    as Crossref asks."""
    agent = f"queve-documents/1.0 (mailto:{mailto})" if mailto else "queve-documents/1.0"
    return httpx.Client(headers={"User-Agent": agent}, timeout=30, follow_redirects=True)


class Lookups:
    """The queries of a part, one at a time, at `rate` per second at most."""

    def __init__(self, mailto: str, rate: float):
        self.mailto, self.wait = mailto, 1 / max(rate, 0.1)
        self.client = lookup_client(mailto)
        self.key = os.environ.get("OPENALEX_API_KEY", "")
        self.last = 0.0

    def get(self, url: str, params: dict) -> dict | None:
        delay = self.last + self.wait - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self.last = time.monotonic()
        try:
            r = self.client.get(url, params=params)
        except httpx.HTTPError:
            return None
        if r.status_code == 404:
            return {}
        if r.status_code == 429:
            time.sleep(5)
            return None
        if r.status_code >= 400:
            return None
        return r.json()

    def by_doi(self, doi: str) -> dict | None:
        params = {"api_key": self.key} if self.key else ({"mailto": self.mailto} if self.mailto else {})
        found = self.get(f"{OPENALEX}/doi:{doi}", params)
        if found:
            return _openalex_item(found)
        found = self.get(f"{CROSSREF}/{doi}", {"mailto": self.mailto} if self.mailto else {})
        return _crossref_item(found["message"]) if found and found.get("message") else ({} if found == {} else None)

    def by_title(self, query: dict) -> dict | None:
        text = " ".join(str(query.get(k) or "") for k in ("title", "author", "year")).strip()
        params = {"query.bibliographic": text[:300], "rows": 3, "select": "DOI,title,container-title,issued,ISSN,"
                  "volume,issue,page,publisher,type,author"}
        if self.mailto:
            params["mailto"] = self.mailto
        found = self.get(CROSSREF, params)
        if found is None:
            return None
        for item in (found.get("message") or {}).get("items") or []:
            candidate = _crossref_item(item)
            year_ok = not query.get("year") or not candidate["year"] or abs(int(candidate["year"]) - int(query["year"])) <= 1
            if year_ok and similar(candidate["title"], query.get("title", "")) >= SAME_TITLE:
                return candidate
        return {}


@handler("documents.doi")
def documents_doi(ctx: Context):
    """{"queries": [{"key", "doi"?, "title"?, "author"?, "year"?}]} → {"results": {key: data, {} if nothing was
    found, absent if it could not be asked (it is asked again another time)}}."""
    queries = json.loads(ctx.input.read_text(encoding="utf-8")).get("queries") or []
    lookups = Lookups(str(ctx.params.get("mailto") or ""), float(ctx.params.get("rate") or 1))
    results, asked = {}, 0
    for query in queries:
        if ctx.cancelled():
            break
        found = lookups.by_doi(query["doi"]) if query.get("doi") else (
            lookups.by_title(query) if query.get("title") else {})
        asked += 1
        if found is not None:
            results[query["key"]] = found
    out = ctx.output("doi.json")
    out.write_text(json.dumps({"results": results}, ensure_ascii=False), encoding="utf-8")
    return out, {"queries": asked}
