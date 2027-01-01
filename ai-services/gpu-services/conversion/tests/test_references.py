"""The references of a batch: GROBID's TEI as JSON, and the DOI from Crossref and OpenAlex, against fakes."""

import json

import httpx
import pytest

from queve_common.executors import base as handlers
from executor import references

TEI = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="en">
 <teiHeader xml:lang="en">
  <fileDesc>
   <titleStmt><title level="a" type="main">Deep learning for   transport networks</title></titleStmt>
   <publicationStmt><date type="published" when="2026-03-01">2026</date></publicationStmt>
   <sourceDesc><biblStruct>
    <analytic>
     <author><persName><forename type="first">Ana</forename><forename type="middle">M</forename><surname>Smith</surname></persName></author>
     <author><persName><forename type="first">Luis</forename><surname>García</surname></persName></author>
     <title level="a" type="main">Deep learning for transport networks</title>
    </analytic>
    <monogr><title level="j">Journal of Networks</title>
     <imprint><biblScope unit="volume">12</biblScope><biblScope unit="page" from="1" to="20"/><date type="published" when="2026"/></imprint>
    </monogr>
    <idno type="DOI">10.1234/JN.2026.1</idno>
   </biblStruct></sourceDesc>
  </fileDesc>
  <profileDesc><abstract><p>We propose a method.</p></abstract>
   <textClass><keywords><term>networks</term><term>learning</term></keywords></textClass></profileDesc>
 </teiHeader>
 <text xml:lang="en">
  <body><p>As shown <ref type="bibr" target="#b0">[1]</ref> and <ref type="bibr" target="#b0">[1]</ref>, also <ref type="bibr" target="#b1">[2]</ref>.</p></body>
  <back><div type="references"><listBibl>
   <biblStruct xml:id="b0">
    <analytic><title level="a" type="main">TCP congestion control</title>
     <author><persName><forename type="first">V</forename><surname>Jacobson</surname></persName></author></analytic>
    <monogr><title level="j">SIGCOMM Computer Communication Review</title>
     <imprint><biblScope unit="volume">18</biblScope><biblScope unit="issue">4</biblScope><date type="published" when="1988"/></imprint></monogr>
    <idno type="DOI">10.1145/52325.52356</idno>
    <note type="raw_reference">V. Jacobson. TCP congestion control. SIGCOMM CCR 18(4), 1988.</note>
   </biblStruct>
   <biblStruct xml:id="b1">
    <monogr><title level="m">Computer Networks</title>
     <author><persName><forename type="first">A</forename><surname>Tanenbaum</surname></persName></author>
     <imprint><publisher>Prentice Hall</publisher><date type="published" when="2003"/></imprint></monogr>
    <note type="raw_reference">A. Tanenbaum. Computer Networks. Prentice Hall, 2003.</note>
   </biblStruct>
  </listBibl></div></back>
 </text>
</TEI>"""


def context(tmp_path, transport, params=None, data=b"%PDF-1.4 fake"):
    source = tmp_path / "input"
    source.write_bytes(data)
    return handlers.Context(part={"id": 1, "params": params or {}}, input=source,
                            slot={"url": "http://grobid:8070", "server": "grobid"}, work=tmp_path,
                            models=httpx.Client(transport=transport))


def test_the_tei_of_grobid_as_json():
    found = references.parse_tei(TEI)
    header = found["header"]
    assert header["title"] == "Deep learning for transport networks" and header["year"] == 2026
    assert header["authors"][0] == {"family": "Smith", "given": "Ana M"} and header["container"] == "Journal of Networks"
    assert header["doi"] == "10.1234/jn.2026.1" and header["abstract"] == "We propose a method."
    assert header["keywords"] == ["networks", "learning"] and header["language"] == "en" and header["pages"] == "1-20"
    tcp, book = found["references"]
    assert (tcp["id"], tcp["mentions"], tcp["year"], tcp["volume"], tcp["issue"]) == ("b0", 2, 1988, "18", "4")
    assert tcp["doi"] == "10.1145/52325.52356" and tcp["raw"].startswith("V. Jacobson")
    assert book["title"] == "Computer Networks" and book.get("book") and book["publisher"] == "Prentice Hall"
    assert book["authors"] == [{"family": "Tanenbaum", "given": "A"}] and book["mentions"] == 1


def test_the_handler_sends_the_pdf_without_consolidating(tmp_path):
    seen = {}

    def answer(request: httpx.Request):
        seen["url"], seen["body"] = str(request.url), request.content
        return httpx.Response(200, text=TEI)

    out, usage = handlers.HANDLERS["documents.references"](context(tmp_path, httpx.MockTransport(answer)))
    assert seen["url"] == "http://grobid:8070/api/processFulltextDocument"
    assert b'name="consolidateCitations"\r\n\r\n0' in seen["body"] and b"includeRawCitations" in seen["body"]
    assert usage == {"references": 2} and len(json.loads(out.read_text())["references"]) == 2


def test_nothing_found_is_not_an_error_and_a_bad_pdf_is_permanent(tmp_path):
    out, usage = handlers.HANDLERS["documents.references"](context(tmp_path, httpx.MockTransport(
        lambda r: httpx.Response(204))))
    assert json.loads(out.read_text()) == {"header": {}, "references": []} and usage == {"references": 0}
    # Also a scanned one, which has no text: asked again, it answers the same.
    for why in ("[BAD_INPUT_DATA] PDF to XML conversion failed", "[NO_BLOCKS] PDF parsing resulted in empty content"):
        with pytest.raises(handlers.Permanent):
            handlers.HANDLERS["documents.references"](context(tmp_path, httpx.MockTransport(
                lambda r, why=why: httpx.Response(500, text=f"<html>… {why}"))))
    with pytest.raises(httpx.HTTPStatusError):        # GROBID down: the part is tried again
        handlers.HANDLERS["documents.references"](context(tmp_path, httpx.MockTransport(
            lambda r: httpx.Response(503, text="busy"))))


def test_the_doi_by_doi_by_title_and_never_with_the_key_of_the_models(tmp_path, monkeypatch):
    asked = []

    def answer(request: httpx.Request):
        asked.append(request)
        url = str(request.url)
        if "openalex.org/works/doi:10.1145" in url:
            return httpx.Response(200, json={"doi": "https://doi.org/10.1145/52325.52356", "title": "TCP congestion control",
                                             "publication_year": 1988, "open_access": {"is_oa": False},
                                             "primary_location": {"source": {"display_name": "SIGCOMM CCR", "issn_l": "0146-4833"}}})
        if "crossref.org/works?" in url:
            title = request.url.params["query.bibliographic"]
            items = [{"DOI": "10.1000/OTHER", "title": ["Something else entirely"], "issued": {"date-parts": [[2003]]}}]
            if "Computer Networks" in title:
                items.append({"DOI": "10.5555/CN", "title": ["Computer networks"], "issued": {"date-parts": [[2003]]},
                              "container-title": [], "author": [{"family": "Tanenbaum", "given": "A"}]})
            return httpx.Response(200, json={"message": {"items": items}})
        return httpx.Response(404)

    monkeypatch.setattr(references, "lookup_client", lambda mailto: httpx.Client(
        transport=httpx.MockTransport(answer), headers={"User-Agent": f"queve-documents/1.0 (mailto:{mailto})"}))
    queries = {"queries": [{"key": "a", "doi": "10.1145/52325.52356"},
                           {"key": "b", "title": "Computer Networks", "author": "Tanenbaum", "year": 2003},
                           {"key": "c", "title": "A title nobody has", "year": 2020}]}
    source = tmp_path / "input"
    source.write_text(json.dumps(queries))
    ctx = handlers.Context(part={"id": 2, "params": {"mailto": "biblioteca@example.org", "rate": 100}}, input=source,
                           slot={"name": "cpu", "server": "local"}, work=tmp_path,
                           models=httpx.Client(headers={"Authorization": "Bearer model-key"}))
    out, usage = handlers.HANDLERS["documents.doi"](ctx)
    results = json.loads(out.read_text())["results"]
    assert results["a"]["container"] == "SIGCOMM CCR" and results["a"]["source"] == "openalex"
    assert results["b"]["doi"] == "10.5555/cn" and results["c"] == {} and usage == {"queries": 3}
    assert all("authorization" not in r.headers for r in asked)
    assert all("mailto:biblioteca@example.org" in r.headers["user-agent"] for r in asked)


def test_similar_titles():
    assert references.similar("Computer Networks", "computer networks.") == 1
    assert references.similar("Deep learning for transport", "Shallow learning for transport") >= 0.7
    assert references.similar("", "x") == 0
