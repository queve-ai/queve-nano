"""The same engine asked by two ways, to know what each one costs (docs/design/runner-placement.md, 5): the
tunnel of the runner, by the link, and a port that the runner opens. With the ladder of the calibration and its client.

    python -m queve_common.calibration.paths --model <served name> --tunnel http://service-link:8000/r/<runner>/<load>
        --port http://<runner>:<port>/<load> [--rounds 12] [--steps 1,2,4,8,16,32] [--seconds 20] [--out <file>] [--double]

From a machine of queve, where the gateway is (the container of the scheduler of the jobs, which has the key of the servers): the keys, in MODEL_SERVERS_KEY (the tunnel) and
RUNNER_DIRECT_KEY (the port, which the runner opens only with RUNNER_DIRECT_BIND: worker/agent/runner/tunnel.py).

**Alternating.** Between two days the same thing varies by 20 or 25 %, much more than what is looked for. So a round takes each
measure by both ways, one right after the other, and the next round the other way round; what is compared is the difference
within each pair. The first round is thrown away (the connections and the caches of before).

**What is measured** in each round and way: `latency`, a request of one token; `first_token` with a short prompt and `first_token_rag`
with one of 6,000 tokens; `gap`, between two pieces of an answer, its median and its 99th percentile; and of each step of the
ladder, the first token (p90) and the tokens per second of all together. And the CPU of the link per request, if it says it.

**The test.** GR47 asks for one thing: whether the port wins, beyond the noise, in the first token (p90) or in the tokens per
second. Those are the two hypotheses, each with one number per round: the mean over the steps of the logarithm of port / tunnel.
Under «the way does not matter» the sign of each difference is a coin: the p-value is that of the permutation of the signs (every
one of them up to 16 rounds; 50,000 drawn, over it), without supposing any distribution, two-sided, and corrected for being two
(Holm). Everything else is described with its own p-value, and decides nothing. With fewer than 8 rounds there is no verdict: not
even the clearest difference could be told from chance.

With --double (an engine that is a double, everything in one machine) the figures say what the pieces cost there, and nothing of a
network: the verdict says so."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import platform
import random
import re
import statistics
import sys
import time
import urllib.request
from dataclasses import dataclass, field

from . import ladder
from .client import Endpoint, Halt, Prompts, ask

ALPHA = 0.05
LEAST_ROUNDS = 8
EXACT = 16                      # rounds up to which every sign is tried
TUNNEL, PORT = "tunnel", "port"
# The two hypotheses of GR47, and which way is better.
DECIDE = {"first_token_p90": "lower", "throughput": "higher"}


@dataclass
class Plan:
    rounds: int = 12
    steps: tuple[int, ...] = ladder.STEPS
    seconds: float = 20
    tokens: int = 128
    latencies: int = 20          # requests of one token, each round and way
    single: int = 5              # requests alone, of each length
    warm: int = 1                # rounds that are thrown away


@dataclass
class Measured:
    """The values of each measure: name -> way -> one value per round."""
    values: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    errors: dict[str, int] = field(default_factory=lambda: {TUNNEL: 0, PORT: 0})
    requests: dict[str, int] = field(default_factory=lambda: {TUNNEL: 0, PORT: 0})

    def add(self, name: str, way: str, value: float) -> None:
        self.values.setdefault(name, {TUNNEL: [], PORT: []})[way].append(value)


def sign_test(differences: list[float], seed: int = 0) -> float:
    """The probability of a mean at least as far from 0 if the sign of each difference were a coin (two-sided)."""
    n = len(differences)
    if n == 0 or all(d == 0 for d in differences):
        return 1.0
    seen = abs(sum(differences)) - 1e-12
    if n <= EXACT:
        far = sum(abs(sum(s * d for s, d in zip(signs, differences))) >= seen for signs in itertools.product((1, -1), repeat=n))
        return far / 2 ** n
    draw, times = random.Random(seed), 50_000
    far = sum(abs(sum(d if draw.random() < 0.5 else -d for d in differences)) >= seen for _ in range(times))
    return (far + 1) / (times + 1)


def interval(differences: list[float], seed: int = 0) -> tuple[float, float]:
    """The 95 % of the mean of the differences, by bootstrap."""
    draw, n = random.Random(seed), len(differences)
    means = sorted(statistics.fmean(draw.choices(differences, k=n)) for _ in range(4_000))
    return means[100], means[3_899]


def holm(found: dict[str, float]) -> dict[str, float]:
    out, highest = {}, 0.0
    for i, (name, p) in enumerate(sorted(found.items(), key=lambda x: x[1])):
        highest = max(highest, min(1.0, p * (len(found) - i)))
        out[name] = highest
    return out


def _alone(endpoint: Endpoint, prompts: Prompts, tokens_in: int, tokens: int, times: int, halt: Halt) -> list:
    return [ask(endpoint, prompts.of(tokens_in), tokens, halt) for _ in range(times)]


def measure(ways: dict[str, Endpoint], plan: Plan, halt: Halt, *, cpu=None, seed: int = 0, say=lambda text: None) -> Measured:
    """`cpu`, the seconds of CPU that the link has used until now, or None."""
    for way, endpoint in ways.items():              # an hour of errors says nothing
        if error := ask(endpoint, "hola", 1, halt).error:
            raise SystemExit(f"the {way} does not answer: {error}")
    found = Measured()
    prompts = Prompts.measured(ways[PORT], halt)
    first = random.Random(seed).randrange(2)
    slo = ladder.Slo(first_token_p90=math.inf, tok_s_p10=0, rag_first_token_p90=math.inf)

    def latency(way):
        got = _alone(ways[way], prompts, 10, 1, plan.latencies, halt)
        return {"latency": [r.seconds for r in got]}, got

    def alone(tokens_in, name):
        def one(way):
            got = _alone(ways[way], prompts, tokens_in, plan.tokens, plan.single, halt)
            gaps = [g for r in got for g in r.gaps]
            out = {name: [r.first_token_s for r in got if r.first_token_s is not None]}
            if name == "first_token" and gaps:
                out |= {"gap": gaps, "gap_p99": [ladder.percentile(gaps, 99)]}
            return out, got
        return one

    def step(users):
        def one(way):
            got = []
            row = ladder.step(ways[way], prompts, users, plan.seconds, plan.tokens, slo, halt, keep=lambda _, __, r: got.append(r))
            out = {f"throughput@{users}": [row["total_tok_s"]]}
            if "first_token_p90" in row:
                out[f"first_token_p90@{users}"] = [ladder.percentile([r.first_token_s for r in got if not r.error], 90)]
            return out, got
        return one

    measures = [latency, alone(ladder.CHAT_TOKENS, "first_token"), alone(ladder.RAG_TOKENS, "first_token_rag"), *map(step, plan.steps)]
    for n in range(plan.rounds + plan.warm):
        for m, one in enumerate(measures):
            order = (TUNNEL, PORT) if (n + m + first) % 2 == 0 else (PORT, TUNNEL)
            for way in order:
                halt.check()
                before = cpu() if cpu is not None and way == TUNNEL else None
                values, replies = one(way)
                halt.check()
                if n < plan.warm:
                    continue
                found.requests[way] += len(replies)
                found.errors[way] += sum(1 for r in replies if r.error)
                for name, some in values.items():
                    if some:
                        found.add(name, way, statistics.median(some))
                if before is not None and replies:
                    found.values.setdefault("link_cpu_ms", {TUNNEL: [], PORT: []})[TUNNEL].append(
                        1000 * (cpu() - before) / len(replies))
        say(f"round {n + 1 - plan.warm} of {plan.rounds}" if n >= plan.warm else "warming up")
    return found


def compare(found: Measured, plan: Plan, *, double: bool = False, seed: int = 0) -> dict:
    """The table and the verdict."""
    rows = []
    for name, by_way in found.values.items():
        a, b = by_way[TUNNEL], by_way[PORT]
        row = {"measure": name, "tunnel": statistics.median(a) if a else None, "port": statistics.median(b) if b else None}
        if a and len(a) == len(b):
            pairs = [y - x for x, y in zip(a, b)]
            low, high = interval(pairs, seed)
            row |= {"difference": statistics.fmean(pairs), "low": low, "high": high, "p": sign_test(pairs, seed)}
        rows.append(row)
    logs = {}
    for name in DECIDE:
        steps = [found.values[f"{name}@{s}"] for s in plan.steps if f"{name}@{s}" in found.values]
        whole = [s for s in steps if len(s[TUNNEL]) == len(s[PORT]) == plan.rounds and min(s[TUNNEL] + s[PORT]) > 0]
        if whole and len(whole) == len(steps):
            logs[name] = [statistics.fmean(math.log(s[PORT][r] / s[TUNNEL][r]) for s in whole) for r in range(plan.rounds)]
    corrected = holm({name: sign_test(d, seed) for name, d in logs.items()})
    decide = {}
    for name, d in logs.items():
        mean = statistics.fmean(d)
        low, high = interval(d, seed)
        better = PORT if (mean < 0) == (DECIDE[name] == "lower") and mean != 0 else TUNNEL
        decide[name] = {"port_over_tunnel": math.exp(mean), "low": math.exp(low), "high": math.exp(high),
                        "p": sign_test(d, seed), "p_corrected": corrected[name], "better": better,
                        "significant": corrected[name] < ALPHA}
    enough = plan.rounds >= LEAST_ROUNDS and len(logs) == len(DECIDE) and not any(found.errors.values())
    wins = [name for name, d in decide.items() if d["significant"] and d["better"] == PORT]
    if not enough:
        verdict = f"no verdict: it needs {LEAST_ROUNDS} rounds, both measures and no error"
    elif wins:
        verdict = f"the port wins, beyond the noise, in {' and '.join(wins)}"
    else:
        verdict = "the port wins in nothing beyond the noise: the tunnel is enough (GR47)"
    if double:
        verdict = f"a double in one machine, which says nothing of a network nor of a GPU. There: {verdict}"
    return {"rows": rows, "decide": decide, "port_wins": bool(wins) if enough else None, "verdict": verdict, "double": double,
            "requests": found.requests, "errors": found.errors, "rounds": plan.rounds, "steps": list(plan.steps),
            "seconds": plan.seconds, "tokens": plan.tokens, "machine": f"{platform.machine()}, {os.cpu_count()} CPUs"}


def table(result: dict) -> str:
    def number(value, name):
        if value is None:
            return "—"
        return f"{value:.1f}" if name.startswith("throughput") else f"{value:.3f}" if name == "link_cpu_ms" else f"{1000 * value:.2f}"
    lines = ["| Measure | Tunnel | Port | Port − tunnel (95 %) | p |", "|---|---|---|---|---|"]
    for row in result["rows"]:
        name = row["measure"]
        unit = "tok/s" if name.startswith("throughput") else "ms"
        gap = f"{number(row['difference'], name)} ({number(row['low'], name)} to {number(row['high'], name)})" if "p" in row else "—"
        lines.append(f"| {name} ({unit}) | {number(row['tunnel'], name)} | {number(row['port'], name)} | {gap} | "
                     f"{'%.3f' % row['p'] if 'p' in row else '—'} |")
    for name, d in result["decide"].items():
        lines.append(f"\n{name}, all the steps: port / tunnel = {d['port_over_tunnel']:.3f} ({d['low']:.3f} to {d['high']:.3f}), "
                     f"p = {d['p']:.4f}, corrected {d['p_corrected']:.4f}")
    lines.append(f"\n{result['requests']} requests, {result['errors']} errors, {result['rounds']} rounds, {result['machine']}")
    lines.append(f"Verdict: {result['verdict']}.")
    return "\n".join(lines)


def cpu_of(url: str):
    """The CPU that the link says that it has used (queve_link_cpu_seconds_total of its /metrics)."""
    def read() -> float:
        with urllib.request.urlopen(url, timeout=10) as r:
            return float(re.search(r"^queve_link_cpu_seconds_total ([0-9.eE+-]+)$", r.read().decode(), re.M).group(1))
    read()
    return read


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m queve_common.calibration.paths", description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", required=True)
    parser.add_argument("--tunnel", required=True, metavar="URL")
    parser.add_argument("--port", required=True, metavar="URL")
    parser.add_argument("--rounds", type=int, default=Plan.rounds)
    parser.add_argument("--steps", default=",".join(map(str, Plan.steps)))
    parser.add_argument("--seconds", type=float, default=Plan.seconds)
    parser.add_argument("--tokens", type=int, default=Plan.tokens)
    parser.add_argument("--link-metrics", metavar="URL", help="the /metrics of the link, for its CPU")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", help="everything, in JSON")
    parser.add_argument("--double", action="store_true", help="the engine is a double, in this machine: no conclusion")
    args = parser.parse_args(argv)
    plan = Plan(rounds=args.rounds, steps=tuple(int(s) for s in args.steps.split(",")), seconds=args.seconds, tokens=args.tokens)
    ways = {TUNNEL: Endpoint(args.tunnel.rstrip("/"), args.model, os.environ.get("MODEL_SERVERS_KEY", "")),
            PORT: Endpoint(args.port.rstrip("/"), args.model, os.environ.get("RUNNER_DIRECT_KEY", ""))}
    began = time.monotonic()
    found = measure(ways, plan, Halt(), cpu=cpu_of(args.link_metrics) if args.link_metrics else None, seed=args.seed,
                    say=lambda text: print(f"{text} ({time.monotonic() - began:.0f} s)", file=sys.stderr, flush=True))
    result = compare(found, plan, double=args.double, seed=args.seed)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({**result, "values": found.values}, f, indent=1)
    print(table(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
