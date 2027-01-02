"""The steps of the AI service «Documents» around its conversions (docs/design/documents-service.md, 9):

- "documents.ai" writes the summary and the reading card of a document with the model of the chat (the slot
  "llm-chat"); a text that does not fit is summarised by sections, and the summaries joined.
- "documents.formats" makes the Word and the LaTeX of a document with pandoc (the slot "cpu"), from its Markdown
  with its figures, its formulas as equations of Word and its doubts as comments of Word.

The conversion of the documents (document.convert, documents.pages, document.render, documents.references and
documents.doi) is the executor of the service of low level gpu-services/conversion, which this image brings
(executors.conversion; worker/Dockerfile). A worker without the slots of these never gets their parts.
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import time
import zipfile

import httpx

from queve_common.executors import Context, Permanent, handler
from queve_common.texts import texts_of

t = texts_of(__file__)

# What the AI does with a document of a batch (documents.ai)

AI_RETRIES = 3


def _chat(ctx: Context, system: str, content: str, max_tokens: int, usage: dict) -> str:
    """One answer of the model of the slot, with its usage added; a server that fails is retried, and then the part
    goes back to the queue."""
    body = {"model": ctx.model(ctx.slot.get("model") or "llm-chat"), "max_tokens": max_tokens, "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}
    if ctx.slot.get("server") == "vllm":
        body["priority"] = ctx.vllm_priority
    body.update(ctx.extra_body)
    last: Exception | None = None
    for attempt in range(AI_RETRIES):
        try:
            r = ctx.models.post(f"{ctx.model_url}/chat/completions", json=body, headers=ctx.queue_headers)
        except httpx.TransportError as e:
            last = e
        else:
            if r.status_code < 400:
                data = r.json()
                u = data.get("usage") or {}
                usage["input_tokens"] += int(u.get("prompt_tokens", 0))
                usage["output_tokens"] += int(u.get("completion_tokens", 0))
                return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            if r.status_code < 500:
                raise Permanent(f"the model refused the request: {r.status_code} {r.text[:200]}")
            last = RuntimeError(f"model server answered {r.status_code}")
        time.sleep(2 * (attempt + 1))
    raise last  # retryable


def sections(text: str, size: int) -> list[str]:
    """The text in pieces of at most `size` characters, cut before a heading or a page mark when it can be, and
    else between paragraphs."""
    if len(text) <= size:
        return [text]
    blocks = re.split(r"\n(?=#{1,6} |<!-- page \d+ -->)", text)
    pieces, current = [], ""
    for block in blocks:
        while len(block) > size:                       # a section longer than a piece: by paragraphs
            cut = block.rfind("\n\n", 0, size)
            cut = cut if cut > size // 4 else size
            if current.strip():
                pieces.append(current.strip())
                current = ""
            pieces.append(block[:cut].strip())
            block = block[cut:]
        if len(current) + len(block) + 1 > size and current:
            pieces.append(current.strip())
            current = ""
        current += "\n" + block
    if current.strip():
        pieces.append(current.strip())
    return [p for p in pieces if p]


def answer_json(answer: str) -> dict:
    """The JSON object of an answer, also inside a block of code or with text around it."""
    found = re.search(r"\{.*\}", answer, re.S)
    try:
        value = json.loads(found.group(0)) if found else None
    except ValueError:
        value = None
    return value if isinstance(value, dict) else {}


@handler("documents.ai")
def documents_ai(ctx: Context):
    p = ctx.params
    text = ctx.input.read_text(encoding="utf-8")
    usage = {"input_tokens": 0, "output_tokens": 0}
    size, tokens = int(p.get("max_chars") or 60000), int(p.get("max_tokens") or 1200)
    pieces = sections(text, size)
    partials: list[str] = []
    result: dict = {"pieces": len(pieces)}
    if len(pieces) > 1 and (p.get("summary") or p.get("card")):
        partials = [_chat(ctx, p["prompts"]["section"], piece, tokens // 2, usage) for piece in pieces]
    if p.get("summary"):
        result["summary"] = (_chat(ctx, p["prompts"]["summary"], text, tokens, usage) if len(pieces) == 1 else
                             _chat(ctx, p["prompts"]["join"], "\n\n".join(partials), tokens, usage)).strip()
    if p.get("card"):
        source = text if len(pieces) == 1 else pieces[0] + "\n\n" + "\n\n".join(partials)
        raw = _chat(ctx, p["prompts"]["card"], source[:size], tokens, usage)
        result["card"] = answer_json(raw)
        if not result["card"]:
            result["card_error"] = t("The model did not give the card in the format asked for.")
    out = ctx.output("ai.json")
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return out, usage


FORMATS = ("docx", "tex")


@handler("documents.formats")
def documents_formats(ctx: Context):
    """A ZIP with `document.md` (the doubts already as comments for pandoc) and its `figuras/` → a ZIP with
    `document.docx` and `document.tex`, those asked. pandoc reads nothing from the network: only that folder."""
    wanted = [f for f in ctx.params.get("formats") or [] if f in FORMATS]
    source, target = ctx.work / "formats-in", ctx.work / "formats-out"
    source.mkdir(exist_ok=True)
    target.mkdir(exist_ok=True)
    with zipfile.ZipFile(ctx.input) as z:
        for name in z.namelist():
            if name.startswith(("/", "\\")) or ".." in name.split("/") or name.endswith("/"):
                continue
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(name))
    if not (source / "document.md").is_file():
        raise Permanent("the part brings no document.md")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for fmt in wanted:
            produced = target / f"document.{fmt}"
            command = ["pandoc", "document.md", "--from", "markdown", "--resource-path", str(source),
                       *(["--standalone"] if fmt == "tex" else []), "--output", str(produced)]
            try:
                done = subprocess.run(command, cwd=source, capture_output=True, text=True, timeout=300)
            except subprocess.TimeoutExpired as e:
                raise Permanent(f"pandoc took too long making the {fmt}") from e
            if done.returncode != 0 or not produced.is_file():
                raise Permanent(f"pandoc could not make the {fmt}: {done.stderr.strip()[:300]}")
            z.write(produced, produced.name)
    result = ctx.output("formats.zip")
    result.write_bytes(out.getvalue())
    return result, {"formats": len(wanted)}
