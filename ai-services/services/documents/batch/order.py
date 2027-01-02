"""Ordering a batch: its options, its limits, its estimate and its first parts, from files or from documents already in «My
documents»."""

from __future__ import annotations

import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from queve_common.documents import stretch_of
from queve_common.jobs import PartSpec
from queve_service import features

from .. import access, analysis, db, governance, storage
from ..governance import JobRefused
from ..models import Document
from ..texts import day, later, moment, t
from .document import converted, reuse
from .references import references_part
from .state import FORMATS, TYPE, JobError, read_file

READINGS = ("auto", "full", "fast")
FIGURES = ("none", "extract", "describe")
DOIS = ("none", "documents", "all")
# Bytes that a page adds in «My documents» besides its original (text, elements, figures), to estimate the room.
BYTES_PER_PAGE = 8000
# What the AI writes for each task, to estimate its cost.
AI_OUTPUT_TOKENS = 800
# The concept of the price «Documents» (its [[price]] in the manifest) of a page by its reading, and of a figure.
PAGE_CONCEPTS = {"fast": "fast_page", "full": "full_page"}


def flag(params: dict, name: str, default: bool) -> bool:
    value = params.get(name)
    if value is None or value == "":
        return default
    return value is True or str(value).strip().lower() in ("1", "true", "yes", "on", "sí", "si")


def options_from(params: dict, analyses: list[analysis.Analysis]) -> dict:
    """The options of a batch, the same for all its documents (3.2). The reading card is marked by itself when most
    of the batch seems articles."""
    reading = str(params.get("reading") or "auto")
    if reading not in READINGS:
        raise JobError(t("The reading is «auto», «full» or «fast»."), "invalid_options")
    figures = str(params.get("figures") or "extract")
    if figures not in FIGURES:
        raise JobError(t("The figures are «none», «extract» or «describe»."), "invalid_options")
    doi = str(params.get("doi") or "none")
    if doi not in DOIS:
        raise JobError(t("The DOI are «none», «documents» or «all»."), "invalid_options")
    readable = [a for a in analyses if not a.problem]
    articles = bool(readable) and sum(a.article for a in readable) * 2 > len(readable)
    references = flag(params, "references", articles and settings.JOBS_DOCUMENTS_REFERENCES)
    asked = params.get("formats") or []
    asked = [f.strip() for f in (asked.split(",") if isinstance(asked, str) else asked) if str(f).strip()]
    if any(f not in FORMATS for f in asked):
        raise JobError(t("The formats are «docx» and «tex»."), "invalid_options")
    return {"reading": reading, "figures": figures, "summary": flag(params, "summary", True),
            "card": flag(params, "card", articles), "references": references,
            "doi": doi if references else "none", "formats": sorted(set(asked)),
            "originals": flag(params, "originals", True), "keep": flag(params, "keep", True)}


def destination(caller, team: bool):
    """Where what is ordered is kept, if there is already something there: in the documents of the team, or in «My documents»."""
    kept = access.team_documents if team else access.my_documents
    return kept(caller.person, caller.project, create=False)


def known_documents(mine) -> dict[str, Document]:
    """The documents already in «My documents» (or in those of the team), by the fingerprint of their original."""
    if mine is None:
        return {}
    found = {}
    for doc in mine.documents.filter(current_version__isnull=False).select_related("current_version"):
        found.setdefault(doc.current_version.original_sha256, doc)
    return found


def _reading(a: analysis.Analysis, chosen: str) -> str:
    if a.kind in analysis.DIRECT:
        return "direct"                         # Markdown and text: taken as they are, without docling
    return a.reading if chosen == "auto" else chosen


def estimate_parts(rows: list[dict], opts: dict) -> list[dict]:
    """What a batch would consume, as parts of its estimate (all of them, without their input): the reading of each new
    document by its pages and its figures described, at the price of its reading («documents-fast», «documents-full»),
    and what the AI does by its tokens. queve reserves what they measure; the page shows the same (estimate_cost)."""
    parts = []
    tasks = int(opts["summary"]) + int(opts["card"])
    model = settings.JOBS_DOCUMENTS_AI_MODEL
    for row in rows:
        redo = opts.get("redo_ai") and row["status"] == "reused"
        if row["status"] != "new" and not redo:
            continue
        if row["status"] == "new" and row["reading"] in ("fast", "full"):
            described = row.get("images", 0) if opts["figures"] == "describe" else 0
            units = {"pages": row["pages"], **({"images": described} if described else {})}
            parts.append({"kind": "documents.pages", "resource": PRICES[row["reading"]], "units": units})
        if tasks:
            chars = min(row["pages"] * analysis.CHARS_PER_PAGE, settings.JOBS_DOCUMENTS_AI_MAX_CHARS * 3)
            parts.append({"kind": "documents.ai", "resource": model,
                          "units": {"input_tokens": chars // 3.5 * tasks, "output_tokens": AI_OUTPUT_TOKENS * tasks}})
    return [p for p in parts if any(p["units"].values())]


def estimate_cost(rows: list[dict], opts: dict, *, now: bool = False) -> Decimal:
    """What the parts of its estimate cost (estimate_parts), at the deferred price; asked «now», at the interactive
    one: what queve reserves of them, to show it before ordering."""
    items = []
    for part in estimate_parts(rows, opts):
        units = part["units"]
        if part["kind"] == "documents.pages":
            reading = next(k for k, v in PRICES.items() if v == part["resource"])
            items += [("documents", PAGE_CONCEPTS[reading], units["pages"]), ("documents", "figure", units.get("images", 0))]
        else:
            items += [(part["resource"], "input", units["input_tokens"]), (part["resource"], "output", units["output_tokens"])]
    return governance.cost(*items, deferred=not now)


def estimate_space(rows: list[dict], opts: dict, mine) -> dict:
    limit = settings.DOCUMENTS_MY_DOCUMENTS_MB * 1024 * 1024
    used = storage.collection_bytes(mine) if mine is not None else 0
    needed = sum(r["size"] + r["pages"] * BYTES_PER_PAGE for r in rows
                 if r["status"] == "new" and not r.get("replaces")) if opts["keep"] else 0
    mb = lambda n: round(n / (1024 * 1024), 1)  # noqa: E731
    return {"used_mb": mb(used), "needed_mb": mb(needed), "limit_mb": settings.DOCUMENTS_MY_DOCUMENTS_MB,
            "fits": used + needed <= limit}


PUBLIC_FIELDS = ("n", "name", "kind", "size", "sha256", "pages", "scanned", "math", "images", "article", "problem",
                 "reading", "status", "same_as", "my_document")


def public_row(row: dict) -> dict:
    return {k: row[k] for k in PUBLIC_FIELDS if k in row}


def _offered(caller) -> None:
    """Who calls may order a batch: the project offers «Documents» by the way they ask (the web, or the API with a
    key), and the type is on."""
    if not caller.offers(governance.DOCUMENTS):
        reason = "" if caller.api else caller.project.refusal(governance.DOCUMENTS)
        raise JobError(reason or (t("You cannot use «Documents» in this project through the API. An owner can allow it.") if caller.api else
                                  t("You cannot use «Documents» in this project. An owner can allow it.")), "service_not_allowed", 403)
    if not (features.enabled("jobs") and features.enabled("jobs_documents")):
        raise JobError(t("This type of job is not available in this service."), "unsupported_type", 404)


def create(caller, files: list[tuple], params: dict, *, estimate_only: bool = False):
    """A batch for who calls (governance.Caller: their project, their person and how they ask): the analysis of each
    file, the options, the cost, the end and the room. With `estimate_only`, that analysis without ordering anything
    (a dict); otherwise the job (governance.Job). Each file, (name, what it is: its bytes, an upload, or a file of queve,
    queve_service.files): a file of queve that is not a ZIP goes to its job as its reference (docs/service-development-guide.md, 13.4),
    not its bytes again. They are looked at on disk, in a folder that goes with the order: never whole in memory."""
    _offered(caller)
    with tempfile.TemporaryDirectory(prefix="documents-batch-") as folder:
        return _create(caller, files, params, Path(folder), estimate_only)


def _on_disk(data, path: Path) -> Path:
    """What a batch brings, as a file of its folder."""
    from queve_service.files import sized

    if isinstance(data, Path):
        return data
    if hasattr(data, "temporary_file_path"):        # a large upload of Django: it is there already
        return Path(data.temporary_file_path())
    with sized(data) as (content, _), path.open("wb") as out:
        if isinstance(content, bytes):
            out.write(content)
        else:
            shutil.copyfileobj(content, out, 1024 * 1024)
    return path


def _create(caller, files: list[tuple], params: dict, folder: Path, estimate_only: bool):
    from queve_service.files import QueveFile

    items: list[tuple[str, Path]] = []
    sources: list = []
    for n, (name, data) in enumerate(files):
        path = _on_disk(data, folder / str(n))
        found = analysis.expand(name, path, folder)
        items += found
        sources += [data if isinstance(data, QueveFile) and found[0][1] is path else None for _ in found]
    if not items:
        raise JobError(t("Some file is missing."), "missing_file")
    if len(items) > settings.JOBS_DOCUMENTS_MAX_FILES:
        raise JobError(t("The batch has {0} files; the maximum is {1}.", len(items), settings.JOBS_DOCUMENTS_MAX_FILES),
                       "too_many_files")
    if sum(path.stat().st_size for _, path in items) > settings.FILE_MAX_BYTES:
        raise JobError(t("The batch exceeds the maximum of {0} MB.", settings.FILE_MAX_BYTES // (1024 * 1024)),
                       "too_large", 413)
    analyses = [analysis.analyse(name, path) for name, path in items]
    opts = options_from(params, analyses)
    # What an owner or an editor converts in a shared project is of the team; what anybody attaches in their chat, never.
    team = params.get("origin") != "chat" and access.of_the_team(caller.person, caller.project)
    mine = destination(caller, team)
    known, seen, rows = known_documents(mine), {}, []
    for n, a in enumerate(analyses, start=1):
        row = {"n": n, **a.as_dict(), "reading": _reading(a, opts["reading"]), "status": "new"}
        if a.problem:
            row["status"] = "skipped"
        elif a.sha256 in seen:
            row["status"], row["same_as"] = "duplicate", seen[a.sha256]
        elif a.sha256 in known:
            row["status"], row["my_document"] = "reused", known[a.sha256].pk
        else:
            seen[a.sha256] = n
        rows.append(row)
    if params.get("pages") and len(rows) == 1 and rows[0]["kind"] == "pdf" and rows[0]["status"] == "new":
        _only_pages(rows[0], str(params["pages"]))
    label = t(" (from the chat)") if params.get("origin") == "chat" else ""
    return _order(caller, rows, [path for _, path in items], opts, estimate_only=estimate_only,
                  now=flag(params, "now", False), label=label, sources=sources, team=team)


def _only_pages(row: dict, pages: str) -> None:
    """Only some pages of a PDF, those that fit in a conversation of the chat (docs/design/chat-processor.md, 3):
    its stretch, its pages to charge and, kept with the document, which they are of how many."""
    try:
        first, _, last = pages.partition("-")
        first, last = max(int(first), 1), min(int(last or first), row["pages"])
    except ValueError:
        raise JobError(t("The pages are a range, such as «1-30»."), "invalid_options") from None
    if first > last:
        raise JobError(t("That range has no pages of the document."), "invalid_options")
    row["page_range"], row["pages_total"], row["pages"] = [first, last], row["pages"], last - first + 1


AGAIN = {"rebuild": later(" (with the corrections)"), "repeat": later(" (repeated)"), "ai": later(" (the AI part, again)")}


def ids_of(value) -> list[int]:
    """The identifiers of some documents of «My documents»: a list, or separated by commas."""
    values = value if isinstance(value, list) else str(value or "").split(",")
    try:
        return [int(v) for v in values if str(v).strip()]
    except ValueError:
        raise JobError(t("The documents are their identifiers, separated by commas."), "invalid_options") from None


def remaining_of(caller) -> float | None:
    """What is left to the person this week (None: no limit), for «4
    % of what you have left» of the estimate (docs/design/custom-services.md, 4.6)."""
    left = governance.quota(caller.project, caller.person).remaining
    return float(left) if left is not None else None


def again(caller, ids: list[int], params: dict, mode: str, *, estimate_only: bool = False):
    """A batch from documents already in «My documents» (6): `rebuild`, its files again with the corrections of
    the review, without converting them nor charging them (only what the AI had not done); `repeat`, converted again
    with other options, as a new version of each; `ai`, what the AI does with them, again."""
    _offered(caller)
    if mode not in AGAIN:
        raise JobError(t("What is repeated is «rebuild», «repeat» or «ai»."), "invalid_options")
    found = {d.pk: (d, team) for team in (True, False) if (kept := destination(caller, team)) is not None
             for d in kept.documents.filter(pk__in=ids, current_version__isnull=False).select_related("current_version")}
    documents = [found[i][0] for i in dict.fromkeys(ids) if i in found]
    # What comes out stays where they are: a batch is of the team or only of its person, never half and half.
    teams = {team for _, team in found.values()}
    if len(teams) > 1:
        raise JobError(t("Some of those documents are of the team and others are only yours: order them separately."),
                       "invalid_options")
    if not documents:
        raise JobError(t("None of those documents is in «My documents»."), "not_found", 404)
    if len(documents) > settings.JOBS_DOCUMENTS_MAX_FILES:
        raise JobError(t("They are {0} documents; the maximum is {1}.", len(documents), settings.JOBS_DOCUMENTS_MAX_FILES),
                       "too_many_files")
    with tempfile.TemporaryDirectory(prefix="documents-batch-") as folder:
        return _again(caller, documents, params, mode, Path(folder), estimate_only, teams.pop())


def _again(caller, documents: list, params: dict, mode: str, folder: Path, estimate_only: bool, team: bool):
    rows, datas = [], []
    if mode == "repeat":
        for n, document in enumerate(documents, start=1):
            with storage.local(document.current_version.original_path) as path:
                datas.append(Path(shutil.copyfile(path, folder / str(n))))
        analyses = [analysis.analyse(d.current_version.original_name, data) for d, data in zip(documents, datas)]
        opts = options_from(params, analyses)
        for n, (document, a) in enumerate(zip(documents, analyses), start=1):
            rows.append({"n": n, **a.as_dict(), "reading": _reading(a, opts["reading"]),
                         "status": "skipped" if a.problem else "new", "replaces": document.pk})
    else:
        opts = options_from(params, [])
        if mode == "ai":
            if not (opts["summary"] or opts["card"]):
                raise JobError(t("What to do again is missing: the summary, the reading card or both."), "invalid_options")
            opts["redo_ai"] = True
        for n, document in enumerate(documents, start=1):
            version = document.current_version
            rows.append({"n": n, "name": version.original_name, "kind": version.extension, "size": version.original_size,
                         "sha256": version.original_sha256, "pages": version.pages, "problem": "",
                         "reading": "direct", "status": "reused", "my_document": document.pk})
            datas.append(b"")
    return _order(caller, rows, datas, opts, estimate_only=estimate_only, label=t(AGAIN[mode]), team=team)


def _order(caller, rows: list[dict], datas: list, opts: dict, *, estimate_only: bool, label: str = "",
           now: bool = False, sources: list | None = None, team: bool = False):
    """The estimate of a batch and, if it is ordered, its job: its inputs, its first parts and, while it is prepared
    (before anything of it runs), what is already done (taken as it is, or already in «My documents»). One new
    document can be asked «now» (3.3): before the queue, at the interactive price, and never with the quota
    exhausted. `team`: what it converts is of the team, which its job says (its params) for who keeps it and who shows it."""
    mine = destination(caller, team)
    new = [r for r in rows if r["status"] == "new"]
    pages = sum(r["pages"] for r in new)
    if pages > settings.JOBS_DOCUMENTS_MAX_PAGES:
        raise JobError(t("The batch has {0} pages to read, more than the {1} of each batch. Split it into several.",
                         pages, settings.JOBS_DOCUMENTS_MAX_PAGES), "too_many_pages")
    # What the AI does with them needs its model in the project (the Distribution checks it when it is ordered).
    models = [settings.JOBS_DOCUMENTS_AI_MODEL] if opts["summary"] or opts["card"] else []
    single = len(rows) == 1 and len(new) == 1
    cost, space = estimate_cost(rows, opts), estimate_space(rows, opts, mine)
    cost_now = estimate_cost(rows, opts, now=True) if single else None
    estimate = {"object": "documents.estimate", "files": len(rows), "new": len(new), "pages": pages,
                "pages_full": sum(r["pages"] for r in new if r["reading"] == "full"), "options": opts,
                "estimated_cost": float(cost), "estimated_cost_now": float(cost_now) if single else None,
                "references_available": settings.JOBS_DOCUMENTS_REFERENCES, "space": space, "documents": [public_row(r) for r in rows]}
    if estimate_only:
        # What it would consume, which queve prices (an estimate by the API of the jobs: Documents.order).
        estimate["parts"] = estimate_parts(rows, opts)
        return estimate
    if now and not single:
        raise JobError(t("«Process now» is for a single new document: for more, «Process when possible», which also costs "
                         "half."), "invalid_options")
    if not new and not any(r["status"] == "reused" for r in rows):
        raise JobError(t("No document of the batch can be read."), "nothing_to_do")
    if opts["keep"] and not space["fits"]:
        room = space["used_mb"], space["limit_mb"], space["needed_mb"]
        raise JobError(t("The batch does not fit in the documents of the team ({0} of {1} MB used; it needs about {2} MB). Delete "
                         "old documents or choose «Do not keep».", *room) if team else
                       t("The batch does not fit in «My documents» ({0} of {1} MB used; it needs about {2} MB). Delete old "
                         "documents or choose «Do not keep».", *room), "limit_reached", 409)
    when = timezone.localtime()
    label = label or (t(" (now)") if now else "")
    inputs = {}
    for row, data, source in zip(rows, datas, sources or [None] * len(rows)):
        if row["status"] == "new":
            row["input"] = f"input/{row['n']}.{row['kind']}"
            # A file of queve as it came (its reference, which queve links into the job), or what is on disk.
            inputs[row["input"]] = source if source is not None else data
    specs = [spec for row in new if row["reading"] != "direct" for spec in page_parts(row, opts)]
    specs += [references_part(row["n"], row["input"], row["pages"]) for row in new
              if opts["references"] and row["kind"] == "pdf"]

    def prepare(job) -> list[PartSpec]:
        # What is already done, in the same transaction as the documents that it keeps in «My documents».
        more = []
        with db.atomic():
            for row in rows:
                if row["status"] == "new" and row["reading"] == "direct":
                    text = read_file(job, row["input"]).decode("utf-8", errors="replace")
                    more += converted(job, row["n"], {"markdown": text, "converter": "direct"})
                elif row["status"] == "reused":
                    more += reuse(job, row)
        return more

    try:
        return governance.jobs().create(
            caller, TYPE, title=(t("Batch of {0} document of {1}", len(rows), day(when)) if len(rows) == 1 else
                                 t("Batch of {0} documents of {1}", len(rows), day(when))) + label,
            params={"options": opts, "documents": rows, "team": team}, parts=specs, estimate=estimate_parts(rows, opts),
            inputs=inputs, metadata={"batch": t("Batch of {0}", moment(when)), "date": f"{when:%Y-%m-%d}",
                                     "documents": {}}, now=now, models=models, prepare=prepare)
    except JobRefused as e:
        if now and e.code == "quota_exceeded":
            raise JobError(e.message + t(" «Process now» needs quota; «Process when possible» can be queued with the quota "
                                         "used up."), e.code, e.status) from None
        raise


def reading_resource(kind: str, reading: str) -> str:
    """Where a document is read: the full reading of a PDF, with the OCR service if it is on (docs/design/ocr.md);
    the rest, with docling."""
    return "ocr" if reading == "full" and kind == "pdf" and features.enabled("ocr") else "docling"


# The model of the price of each reading, which the executor of the conversion writes in the usage of the part with the
# pages and the figures charged (gpu-services/conversion/executor/convert.py, priced): the manifest only says paths.
PRICES = {"fast": "documents-fast", "full": "documents-full"}


def page_parts(row: dict, opts: dict) -> list[PartSpec]:
    """The parts that convert a document: one, or one for each stretch of a long PDF."""
    resource, pages = reading_resource(row["kind"], row["reading"]), row["pages"]
    stretch = stretch_of(settings.JOBS_DOCUMENTS_PART_PAGES, resource, row["reading"])
    first, last = row.get("page_range") or (1, pages)
    ranges = ([(a, min(a + stretch - 1, last)) for a in range(first, last + 1, stretch)]
              if row["kind"] == "pdf" and (pages > stretch or row.get("page_range")) else [None])
    describe = opts["figures"] == "describe"
    # The full reading of the scanned pages is that of a model that sees images, if there is one: ingest.scanned.
    seen = settings.JOBS_DOCUMENTS_AI_MODEL in getattr(settings, "CHAT_PROCESSOR_VISION", set()) and resource == "docling" and row["reading"] == "full"
    scanned = {"scanned_pages": row["scanned_pages"], "pages_model": settings.JOBS_DOCUMENTS_AI_MODEL} if seen and row.get("scanned_pages") else {}
    return [PartSpec(kind="documents.pages", resource=resource, input_path=row["input"],
                     units=(r[1] - r[0] + 1) if r else pages,
                     params={"n": row["n"], "stretch": i, "stretches": len(ranges), "filename": f"document.{row['kind']}",
                             "reading": row["reading"], "figures": opts["figures"], "describe_figures": describe,
                             "figures_model": settings.JOBS_DOCUMENTS_AI_MODEL if describe else "",
                             "elements": True, "layout": row["kind"] == "pdf", "prices": PRICES, **scanned,
                             **({"page_range": list(r)} if r else {})})
            for i, r in enumerate(ranges)]
