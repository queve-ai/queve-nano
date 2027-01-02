"""Which norms of an expert another one of them says that it repeals, for who manages it. A norm that is no longer in force is not searched
(Document.in_force), and nothing says it by itself: two versions of the same one answer as if both were.

By rules, and not by a model: it costs nothing, and it always shows the sentence. It only says that it seems so, and a person decides. What
repeals «whatever opposes it», only an article of another one, or a norm that is not here, is not said."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from .models import Collection, Document

KINDS = r"(?:normativa|norma|reglamento|estatutos?|acuerdo|instrucci[oó]n|resoluci[oó]n|orden|decreto|ordenanza|protocolo|c[oó]digo|ley)"
SENTENCE = re.compile(r"[^.\n]*(?:\.(?=\d|[a-z])[^.\n]*)*")
REPEALS = re.compile(r"\b(?:qued(?:a|an|ará|arán)\s+(?:\w+mente\s+)?derogad[oa]s?|(?<!por el que )(?<!por la que )se\s+derogan?)\b", re.I)
NAME = re.compile(rf"\b(?P<name>{KINDS}\b[^,.;:(]*?)(?=[,.;:(]|\s+(?:aprobad|publicad|qued|as[ií]\s+como|en\s+(?:cuanto|todo))|$)", re.I)
# What goes just before a name that is not the one that is repealed: this same norm, or a part of another one.
OTHER = re.compile(r"(?:\b(?:presente|est[ae]|dicha|dicho)\s+|\b(?:art[ií]culos?|disposici[oó]n(?:es)?|apartados?|cap[ií]tulos?|t[ií]tulos?|anexos?)\b[^.;]{0,90}?\b(?:del|de\s+la)\s+)$", re.I)
DATE = re.compile(r"\b(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+(?:de\s+|del\s+)?(\d{4})\b", re.I)
NUMBER = re.compile(r"\b(\d{1,5})\s*[/-]\s*((?:19|20)\d\d)\b")          # «63/2006», and in the name of a file «63-2006»
YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
FIGURE = re.compile(r"^(?:Descripción de la figura:.*|<!--.*?-->|!\[.*)$", re.M)
# They are in the name of any norm, and do not tell one from another.
COMMON = set("normativa norma reglamento estatuto estatutos acuerdo instruccion resolucion orden decreto ordenanza protocolo codigo ley anterior vigente "
             "reguladora regulador regula regulacion sobre para por que del los las una uno con sus universidad centro consejo gobierno general".split())
HEAD, QUOTE = 2500, 400


@dataclass(frozen=True)
class Name:
    """How a norm calls itself: its words, the dates and the numbers that it says at its start, and its year."""

    words: set[str]
    dates: set[tuple]
    numbers: set[tuple]
    year: int


@dataclass(frozen=True)
class Repeal:
    document: Document          # which seems to be repealed
    by: Document
    quote: str


def words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {word for word in re.findall(r"[a-z]{3,}", plain)} - COMMON


def _name(title: str, text: str) -> Name:
    head = FIGURE.sub("", text[:HEAD])
    lines = [line for line in head.split("\n") if re.search(rf"\b{KINDS}\b", line, re.I) and not re.match(r"\W*(?:art[ií]culo|cap[ií]tulo)\b", line, re.I)]
    approved = [line for line in head.split("\n") if re.search(r"\baprobad[oa]", line, re.I)]
    dates, numbers = _dates(" ".join([*lines[:4], *approved[:2]])), set(NUMBER.findall(title)) or set(NUMBER.findall(" ".join(lines[:1])))
    years = [int(year) for year in YEAR.findall(title)] or [int(year) for _, year in numbers] or [year for *_, year in dates]
    return Name(words(" ".join([title, *lines[:3]])), dates, numbers, max(years, default=0))


def _dates(text: str) -> set[tuple]:
    return {(int(day), month.lower(), int(year)) for day, month, year in DATE.findall(text)}


def named(text: str) -> list[tuple[str, set[tuple], set[tuple], str]]:
    """What a norm says that it repeals by its name: the name, the dates and the numbers of the sentence, and the sentence."""
    found = []
    for match in SENTENCE.finditer(text):
        sentence = " ".join(match[0].split())
        if not REPEALS.search(sentence):
            continue
        for name in NAME.finditer(sentence):
            if not OTHER.search(sentence[:name.start()]):
                found.append((name["name"], _dates(sentence[name.end():name.end() + 160]), set(NUMBER.findall(sentence)), sentence[:QUOTE]))
    return found


def of(collection: Collection) -> list[Repeal]:
    """Those that nobody has decided yet."""
    if collection.template != Collection.Template.NORMS:
        return []
    norms = list(collection.documents.filter(current_version__isnull=False, in_force=True).select_related("current_version"))
    texts = {norm.pk: norm.current_version.text for norm in norms}
    names = {norm.pk: _name(norm.title, texts[norm.pk]) for norm in norms}
    # A word of most of them, such as those of the name of the organization, does not tell one from another.
    often = Counter(word for known in names.values() for word in known.words)
    usual = {word for word, times in often.items() if len(norms) > 3 and times > len(norms) / 2}
    found: dict[int, Repeal] = {}
    for by in norms:
        for name, dates, numbers, quote in named(texts[by.pk]):
            wanted = words(name) - usual
            for norm in norms:
                known = names[norm.pk]
                # Two with almost the same name are told apart by their number or their date, and none is repealed by one from before.
                another = (numbers and known.numbers and not numbers & known.numbers) or (dates and known.dates and not dates & known.dates)
                later = known.year and names[by.pk].year and known.year > names[by.pk].year
                if (norm.pk != by.pk and norm.pk not in found and wanted and wanted <= known.words and not another and not later
                        and by.pk not in norm.kept_in_force):
                    found[norm.pk] = Repeal(norm, by, quote)
    # Two that name each other: nobody knows which is the last one.
    return [one for pk, one in found.items() if not (one.by.pk in found and found[one.by.pk].by.pk == pk)]
