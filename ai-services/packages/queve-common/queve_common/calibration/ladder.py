"""The ladder: so many generations at a time, without pauses, for a while each step, until one no longer meets the SLO.
What a load can do is the last step that meets it, in generations at a time, never in people (GR16)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..texts import Texts
from .client import Endpoint, Halt, Prompts, Reply, ask

t = Texts(Path(__file__).resolve().parents[1])

STEPS = (1, 2, 4, 8, 16, 32)
# Of each profile: the tokens that come in. A question of a chat, one with the fragments of its sources, a document.
CHAT_TOKENS, RAG_TOKENS, DOCUMENT_TOKENS = 500, 6_000, 15_000


@dataclass(frozen=True)
class Slo:
    """What a generation needs (GR15): its first token (the 90th percentile, in seconds) and its speed (the 10th, in tok/s)
    of a chat; the first token of one with fragments. And no error."""
    first_token_p90: float = 3
    tok_s_p10: float = 20
    rag_first_token_p90: float = 6


def percentile(values: list[float], q: float) -> float:
    """The percentile q (0–100), with linear interpolation."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def judge(replies: list[tuple[str, Reply]], slo: Slo, users: int, seconds: float) -> dict:
    """A step: what was measured and whether it meets the SLO, or why not."""
    errors = [r.error for _, r in replies if r.error]
    row: dict = {"users": users, "requests": len(replies), "errors": len(errors)}
    why = t("{0} of {1} requests with an error ({2})", len(errors), len(replies), errors[0]) if errors else ""
    for profile, limit in (("chat", slo.first_token_p90), ("rag", slo.rag_first_token_p90)):
        good = [r for p, r in replies if p == profile and not r.error]
        if not good:
            continue
        prefix = "" if profile == "chat" else "rag_"
        first = [r.first_token_s for r in good]
        row[prefix + "first_token_p50"] = round(percentile(first, 50), 3)
        row[prefix + "first_token_p90"] = round(percentile(first, 90), 3)
        if percentile(first, 90) > limit:
            why = why or t("the first token of {0} takes {1} s (p90), more than {2}", profile, f"{percentile(first, 90):.1f}", f"{limit:g}")
        if profile == "chat":
            speeds = [s for r in good if (s := r.tok_s) is not None]
            if speeds:
                row["tok_s_p50"], row["tok_s_p10"] = round(percentile(speeds, 50), 1), round(percentile(speeds, 10), 1)
            if not speeds or percentile(speeds, 10) < slo.tok_s_p10:
                why = why or t("it writes at {0} tok/s (p10), less than {1}", f"{row.get('tok_s_p10', 0):g}", f"{slo.tok_s_p10:g}")
    row["total_tok_s"] = round(sum(r.tokens for _, r in replies if not r.error) / max(seconds, 0.001), 1)
    if not replies:
        why = t("no requests")
    return {**row, "ok": not why, **({"reason": why} if why else {})}


def step(endpoint: Endpoint, prompts: Prompts, users: int, seconds: float, tokens: int, slo: Slo, halt: Halt,
         keep: Callable[[str, int, Reply], None] = lambda *_: None, rag_every: int = 0) -> dict:
    """`users` generations at a time for `seconds`: each user asks again as soon as it has its answer, at least once, and
    what is in progress at the end finishes. With `rag_every`, one user of so many asks with the fragments of a RAG."""
    replies: list[tuple[str, Reply]] = []
    lock = threading.Lock()
    began = time.monotonic()

    def user(i: int) -> None:
        profile = "rag" if rag_every and i % rag_every == rag_every - 1 else "chat"
        while not halt.over():
            reply = ask(endpoint, prompts.of(RAG_TOKENS if profile == "rag" else CHAT_TOKENS), tokens, halt)
            if halt.over():
                return                       # cut: it says nothing of the engine
            with lock:
                replies.append((profile, reply))
                keep(profile, users, reply)
            if time.monotonic() - began >= seconds:
                return
            if reply.error:
                time.sleep(0.2)

    threads = [threading.Thread(target=user, args=(i,), daemon=True) for i in range(users)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    halt.check()
    return judge(replies, slo, users, time.monotonic() - began)


def climb(steps, run: Callable[[int], dict]) -> tuple[int, list[dict]]:
    """The steps in their order until one does not meet the SLO: (the last that does, 0 if none; every step)."""
    best, rows = 0, []
    for users in steps:
        row = run(users)
        rows.append(row)
        if not row["ok"]:
            break
        best = users
    return best, rows


def confirm(known: int, run: Callable[[int], dict]) -> tuple[int, list[dict]]:
    """Only what is known: one, the known step and the next one; if the known one is not reached, the steps below it."""
    after = next((s for s in STEPS if s > known), None)
    best, rows = climb(sorted({1, known, *([after] if after else [])}), run)
    if 0 < best < known:
        best_below, more = climb([s for s in STEPS if best < s < known], run)
        best, rows = max(best, best_below), rows + more
    return best, rows
