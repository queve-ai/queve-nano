"""The embeddings and the reranker of the double: vectors of its words (without the most common ones of Spanish and
English, and without their usual endings; each one hashed to one dimension, with a sign), so that two texts that
share words are near and the search of the documents finds the fragment that has the words of the question; and the
reranker, the cosine of those vectors: 0 for a document without any word of the question. Deterministic, without a
model."""

from __future__ import annotations

import base64
import hashlib
import math
import re
import struct
import unicodedata

WORD = re.compile(r"\w+")
# The prefixes of e5 (DOCUMENTS_QUERY_PREFIX and DOCUMENTS_PASSAGE_PREFIX of env/cpu.env): not words of the text.
PREFIX = re.compile(r"^\s*(query|passage)\s*:\s*", re.I)
STOPWORDS = set("""
a al algo como con cual cuales cuando de del donde el ella ellos en entre es esta este esto estos fue ha hay la las le
lo los mas me mi muy no nos o para pero por que quien se ser si sin sobre son su sus te tu un una uno unos y ya yo
qué cuál cómo dónde cuándo quién está están eso esa ese otra otro sí más también
the of and or to in on at for from by with is are was be been it its this that these those an as what which who how
do does can you your i we they he she not no yes
""".split())
ENDINGS = ("aciones", "acion", "iones", "cion", "mente", "ings", "ing", "es", "s", "ed")


def words(text) -> list[str]:
    """Its words, in lower case and without accents; a list of token ids (what some clients of OpenAI send), its
    numbers."""
    if isinstance(text, list):
        return [str(t) for t in text]
    text = unicodedata.normalize("NFKD", PREFIX.sub("", str(text)).lower())
    found = WORD.findall("".join(c for c in text if not unicodedata.combining(c)))
    return [stem(w) for w in found if w not in STOPWORDS and stem(w) not in STOPWORDS]


def stem(word: str) -> str:
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[:-len(ending)]
    return word


def vector(text, dimensions: int) -> list[float]:
    values = [0.0] * dimensions
    found = words(text)
    for word in found:
        digest = hashlib.blake2b(word.encode(), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        values[index] += 1.0 if digest[4] & 1 else -1.0
    if not found:   # without words: some vector of length 1 all the same, different for each text
        digest = hashlib.sha256(str(text).encode()).digest()
        values[int.from_bytes(digest[:4], "big") % dimensions] = 1.0
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [round(v / norm, 6) for v in values]


def encoded(values: list[float], encoding: str):
    """As the client asks for it: a list of numbers, or base64 of float32 (what the client of OpenAI asks by
    default)."""
    if encoding == "base64":
        return base64.b64encode(struct.pack(f"<{len(values)}f", *values)).decode()
    return values


def score(query, document, dimensions: int = 384) -> float:
    """How relevant a document is to a query, between 0 and 1."""
    a, b = vector(query, dimensions), vector(document, dimensions)
    return round(max(0.0, min(1.0, sum(x * y for x, y in zip(a, b)))), 6)


def raw(score: float, logit: bool) -> float:
    """A score of the double as a cross-encoder gives it: its raw score (from -8, nothing in common, to 8), or the sigmoid
    of it."""
    value = 16 * score - 8
    return value if logit else 1 / (1 + math.exp(-value))


def tokens(text) -> int:
    """About as many tokens as a tokenizer would count: its words and its signs."""
    if isinstance(text, list):
        return len(text)
    return max(1, len(re.findall(r"\w+|[^\w\s]", str(text))))
