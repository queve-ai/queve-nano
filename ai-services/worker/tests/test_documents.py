"""The steps of «Documentos» (services/documents/executor, which the conftest loads; here, and not in
services/documents/tests, because they run with pandoc in the image of scripts/test.sh unit): the summary and the card
(documents.ai) against a fake model server, and the Word and the LaTeX (documents.formats) with a fake pandoc and, if
there is one, the real one. The conversion is tested in its folder (gpu-services/conversion/tests)."""

import io
import json
import os
import shutil

import httpx
import pytest

from executors import base as handlers
from executors.documents import steps as documents

def ai_context(tmp_path, transport, params, text):
    source = tmp_path / "input"
    source.write_text(text, encoding="utf-8")
    return handlers.Context(part={"id": 3, "params": params}, input=source,
                            slot={"url": "http://llm-chat:8000/v1", "server": "llamacpp", "model": "llm-chat"},
                            work=tmp_path, models=httpx.Client(transport=transport))


PROMPTS = {"summary": "RESUMEN", "section": "PARTE", "join": "UNE", "card": "FICHA"}


def test_the_summary_and_the_card_of_a_document(tmp_path):
    asked = []

    def answer(request: httpx.Request):
        body = json.loads(request.content)
        asked.append((body["messages"][0]["content"], body["messages"][1]["content"]))
        content = '```json\n{"objetivo": {"valor": "Medir", "pagina": 2}}\n```' if asked[-1][0] == "FICHA" else "Trata de X."
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 100, "completion_tokens": 10}})

    params = {"summary": True, "card": True, "prompts": PROMPTS, "max_chars": 1000}
    out, usage = handlers.HANDLERS["documents.ai"](ai_context(tmp_path, httpx.MockTransport(answer), params, "# A\n\ntexto"))
    data = json.loads(out.read_text())
    assert data["summary"] == "Trata de X." and data["card"] == {"objetivo": {"valor": "Medir", "pagina": 2}}
    assert [a[0] for a in asked] == ["RESUMEN", "FICHA"] and usage == {"input_tokens": 200, "output_tokens": 20}


def test_a_summary_in_a_lent_server_has_the_priority_that_queve_says_with_the_part(tmp_path):
    seen = []

    def answer(request: httpx.Request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "Trata de X."}}], "usage": {}})

    ctx = ai_context(tmp_path, httpx.MockTransport(answer), {"summary": True, "prompts": PROMPTS, "max_chars": 1000}, "texto")
    ctx.slot["server"] = "registered"
    ctx.part["queue"] = {"body": {"priority": 900}}
    handlers.HANDLERS["documents.ai"](ctx)
    assert [body["priority"] for body in seen] == [900]


def test_a_long_document_is_summarised_by_sections(tmp_path):
    asked = []

    def answer(request: httpx.Request):
        body = json.loads(request.content)
        asked.append(body["messages"][0]["content"])
        return httpx.Response(200, json={"choices": [{"message": {"content": f"parte {len(asked)}"}}], "usage": {}})

    text = "\n".join(f"# Sección {i}\n\n" + "palabra " * 60 for i in range(6))
    out, _ = handlers.HANDLERS["documents.ai"](ai_context(tmp_path, httpx.MockTransport(answer),
                                                          {"summary": True, "prompts": PROMPTS, "max_chars": 900}, text))
    data = json.loads(out.read_text())
    assert data["pieces"] > 1 and asked.count("PARTE") == data["pieces"] and asked[-1] == "UNE"
    assert all(len(piece) <= 900 for piece in documents.sections(text, 900))


def test_a_card_that_is_not_json_says_so(tmp_path):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "no sé"}}]}))
    out, _ = handlers.HANDLERS["documents.ai"](ai_context(tmp_path, transport, {"card": True, "prompts": PROMPTS}, "x"))
    assert json.loads(out.read_text())["card_error"]


# -- The Word and the LaTeX ------------------------------------------------------------------------------------

def _formats_input(tmp_path, md="# T\n\nTexto ![Figura 1](figuras/figura-1.png)\n", extra=None):
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("document.md", md)
        z.writestr("figuras/figura-1.png", b"png")
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buffer.getvalue()


def _fake_pandoc(tmp_path, monkeypatch, exit_code=0):
    """A pandoc that writes its output and says what it was asked."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "pandoc"
    script.write_text("#!/bin/sh\necho \"$@\" >> \"$PANDOC_LOG\"\nwhile [ $# -gt 0 ]; do\n"
                      "  if [ \"$1\" = --output ]; then echo made > \"$2\"; fi; shift\ndone\n"
                      f"exit {exit_code}\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("PANDOC_LOG", str(tmp_path / "pandoc.log"))


def test_the_word_and_the_latex_of_a_document(tmp_path, monkeypatch):
    import zipfile

    _fake_pandoc(tmp_path, monkeypatch)
    source = tmp_path / "input"
    source.write_bytes(_formats_input(tmp_path, extra={"../fuera.txt": b"x"}))
    work = tmp_path / "work"
    work.mkdir()
    ctx = handlers.Context(part={"id": 3, "params": {"formats": ["docx", "tex", "exe"]}}, input=source,
                           slot={"name": "cpu", "server": "local"}, work=work, models=httpx.Client())
    out, usage = handlers.HANDLERS["documents.formats"](ctx)
    assert sorted(zipfile.ZipFile(out).namelist()) == ["document.docx", "document.tex"] and usage == {"formats": 2}
    log = (tmp_path / "pandoc.log").read_text().splitlines()
    assert "--resource-path" in log[0] and "--standalone" not in log[0] and "--standalone" in log[1]
    assert (work / "formats-in" / "figuras" / "figura-1.png").is_file() and not (work / "fuera.txt").exists()


def test_pandoc_failing_is_permanent(tmp_path, monkeypatch):
    _fake_pandoc(tmp_path, monkeypatch, exit_code=64)
    source = tmp_path / "input"
    source.write_bytes(_formats_input(tmp_path))
    ctx = handlers.Context(part={"id": 4, "params": {"formats": ["docx"]}}, input=source,
                           slot={"name": "cpu", "server": "local"}, work=tmp_path, models=httpx.Client())
    with pytest.raises(handlers.Permanent):
        handlers.HANDLERS["documents.formats"](ctx)


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc is not installed here (it is in the image)")
def test_with_the_real_pandoc_the_doubts_are_comments_of_word(tmp_path):
    import zipfile

    md = ('# T\n\nTexto con [esta fórmula no se puede pintar]{.comment-start id="0" author="queve"}$x^2$'
          '[]{.comment-end id="0"}.\n\n$$E = mc^2$$\n')
    source = tmp_path / "input"
    source.write_bytes(_formats_input(tmp_path, md=md))
    ctx = handlers.Context(part={"id": 5, "params": {"formats": ["docx", "tex"]}}, input=source,
                           slot={"name": "cpu", "server": "local"}, work=tmp_path, models=httpx.Client())
    out, _ = handlers.HANDLERS["documents.formats"](ctx)
    produced = zipfile.ZipFile(out)
    docx = zipfile.ZipFile(io.BytesIO(produced.read("document.docx")))
    assert "esta fórmula no se puede pintar" in docx.read("word/comments.xml").decode()
    assert "<m:oMath" in docx.read("word/document.xml").decode()
    assert b"\\documentclass" in produced.read("document.tex")
